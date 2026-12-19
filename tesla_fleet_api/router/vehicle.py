from __future__ import annotations

import asyncio
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable, TypeVar

import bleak.exc
from tesla_protocol.command.vcsec_pb2 import VehicleSleepStatus_E, VehicleStatus

from tesla_fleet_api.const import LOGGER
from tesla_fleet_api.exceptions import TeslaFleetError
from tesla_fleet_api.router.base import (
    HealthCheck,
    PrimaryT,
    ResultHandler,
    Router,
    SecondaryT,
)
from tesla_fleet_api.tesla.vehicle.reads import VehicleRead

T = TypeVar("T")

Unsubscribe = Callable[[], None]

# A read that fails for one of these reasons is expected (the car went to
# sleep, left range, or refused); it is logged at debug and its callback
# skipped. bleak-esphome raises a bare TimeoutError, not a BleakError.
_EXPECTED_READ_ERRORS: tuple[type[BaseException], ...] = (
    bleak.exc.BleakError,
    TeslaFleetError,
    TimeoutError,
)


class _TurnQueue:
    """One-at-a-time turns where waiting commands always go before waiting reads.

    A granted turn is handed straight to the next waiter on release, so a new
    arrival can never slip in between. Nothing here cancels or times out a
    running turn: a Bluetooth read cancelled mid-message leaves its late reply
    in the domain queue, where the next infotainment command would take it and
    fail to decrypt.
    """

    def __init__(self) -> None:
        self._busy = False
        self._owner: asyncio.Task[Any] | None = None
        self._commands: deque[asyncio.Future[None]] = deque()
        self._reads: deque[asyncio.Future[None]] = deque()

    def held_by_current_task(self) -> bool:
        return self._owner is not None and self._owner is asyncio.current_task()

    async def acquire(self, *, command: bool) -> None:
        if not self._busy and not self._commands and not self._reads:
            self._busy = True
        else:
            future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            waiters = self._commands if command else self._reads
            waiters.append(future)
            try:
                await future
            except asyncio.CancelledError:
                if future.done() and not future.cancelled():
                    # The turn was handed over just before the cancel landed;
                    # pass it on so the queue does not stall.
                    self.release()
                elif future in waiters:
                    waiters.remove(future)
                raise
        self._owner = asyncio.current_task()

    def release(self) -> None:
        self._owner = None
        for waiters in (self._commands, self._reads):
            while waiters:
                future = waiters.popleft()
                if not future.done():
                    # The turn stays busy: it passes directly to this waiter.
                    future.set_result(None)
                    return
        self._busy = False


@dataclass
class _Registration:
    read_type: VehicleRead[Any]
    callbacks: list[Callable[[Any], None]] = field(
        default_factory=lambda: []  # pyright: ignore[reportUnknownLambdaType]
    )


class VehicleRouter(Router[PrimaryT, SecondaryT]):
    """A :class:`Router` over vehicle instances, with one queue per car.

    Pairs (or chains) a local primary — typically a :class:`VehicleBluetooth` —
    with one or more cloud fallbacks (e.g. a ``TeslemetryVehicle``), routing each
    command to the primary first and failing over down the chain. See
    :class:`Router` for the full dispatch, failover, and health-check semantics.

    Every routed call (cloud or Bluetooth) and every registered Bluetooth read
    takes one turn in this router's queue, so they run one at a time. Commands
    run in arrival order and go ahead of waiting reads; a running read always
    finishes. Code that reaches :attr:`primary` directly takes a turn with
    ``async with router.turn():``. Two routers over the same car have two
    queues, so use one router per car.

    Reads are registered by type (:meth:`register_read`). They run when the
    router learns the car woke (its primary's sleep-status broadcasts, or
    :meth:`set_awake`) and each time :meth:`request_reads` is called while the
    car is awake, for example from a coordinator's refresh interval. The router
    has no timer of its own and never wakes the car to read.
    """

    _queue: _TurnQueue
    _registrations: dict[str, _Registration]
    _awake: bool
    _pending: dict[str, None]
    _running: str | None
    _worker: asyncio.Task[None] | None
    _sleep_unsubscribe: Unsubscribe | None

    def __init__(
        self,
        primary: PrimaryT,
        secondary: SecondaryT,
        *more_backends: Any,
        health: HealthCheck | None = None,
        on_result: ResultHandler | None = None,
    ) -> None:
        super().__init__(
            primary, secondary, *more_backends, health=health, on_result=on_result
        )
        self._queue = _TurnQueue()
        self._registrations = {}
        self._awake = False
        # Insertion-ordered set of read type names waiting for a turn.
        self._pending = {}
        self._running = None
        self._worker = None
        self._sleep_unsubscribe = None

    # -- Queue ---------------------------------------------------------------

    @asynccontextmanager
    async def turn(self) -> AsyncIterator[None]:
        """Hold this car's queue, with command priority, for the block.

        Routed calls made inside the block by the same task run at once
        instead of waiting for a turn they already hold.
        """
        if self._queue.held_by_current_task():
            yield
            return
        await self._queue.acquire(command=True)
        try:
            yield
        finally:
            self._queue.release()

    def _dispatch(
        self,
        name: str,
        targets: list[tuple[Any, Callable[..., Any]]],
    ) -> Callable[..., Awaitable[Any]]:
        routed = super()._dispatch(name, targets)

        async def _queued(*args: Any, **kwargs: Any) -> Any:
            async with self.turn():
                return await routed(*args, **kwargs)

        _queued.__name__ = routed.__name__
        _queued.__qualname__ = routed.__qualname__
        return _queued

    # -- Reads ---------------------------------------------------------------

    @property
    def awake(self) -> bool:
        """Whether the router currently believes the car is awake."""
        return self._awake

    def register_read(
        self, read_type: VehicleRead[T], callback: Callable[[T], None]
    ) -> Unsubscribe:
        """Run ``read_type`` and pass each value it reads to ``callback``.

        ``callback`` receives only successfully decoded values; a failed read
        or an empty reply calls nothing. Registering while the car is awake
        queues the read. Returns a function that removes this callback.
        """
        primary = self.primary
        if not callable(getattr(primary, "vehicle_state", None)) or not callable(
            getattr(primary, "wait_for_infotainment", None)
        ):
            raise TypeError(
                f"{type(primary).__name__} cannot run Bluetooth reads: it needs "
                "vehicle_state() and wait_for_infotainment()"
            )
        registration = self._registrations.get(read_type.name)
        if registration is None:
            registration = _Registration(read_type)
            self._registrations[read_type.name] = registration
        elif registration.read_type is not read_type:
            raise ValueError(
                f"A different read type is already registered as {read_type.name!r}"
            )
        registration.callbacks.append(callback)
        self._follow_sleep_status()
        if self._awake:
            self._queue_reads([read_type.name])

        def unsubscribe() -> None:
            current = self._registrations.get(read_type.name)
            if current is not registration or callback not in registration.callbacks:
                return
            registration.callbacks.remove(callback)
            if not registration.callbacks:
                del self._registrations[read_type.name]
                self._pending.pop(read_type.name, None)
            if not self._registrations and self._sleep_unsubscribe is not None:
                self._sleep_unsubscribe()
                self._sleep_unsubscribe = None

        return unsubscribe

    def set_awake(self, awake: bool) -> None:
        """Tell the router whether the car is awake, e.g. from the cloud stream.

        A change to awake queues every registered read. Must be called from
        the event loop.
        """
        if awake == self._awake:
            return
        self._awake = awake
        if awake:
            self._queue_reads(list(self._registrations))
        else:
            self._pending.clear()

    def request_reads(self, *read_types: VehicleRead[Any]) -> None:
        """Queue the given registered reads, or every registered read if none are given.

        Call it from a coordinator's refresh interval, or when the car comes
        into Bluetooth range while already awake. Each queued read takes its
        own turn behind any waiting command, and its value goes to the
        callbacks passed to :meth:`register_read`. A read already waiting or
        running is not queued again; a read type that is not registered is
        ignored. Does nothing while the car is not awake, so a refresh never
        reaches a sleeping car. Must be called from the event loop.
        """
        if not self._awake:
            return
        if not read_types:
            self._queue_reads(list(self._registrations))
            return
        names: list[str] = []
        for read_type in read_types:
            registration = self._registrations.get(read_type.name)
            if registration is not None and registration.read_type is read_type:
                names.append(read_type.name)
        self._queue_reads(names)

    def _follow_sleep_status(self) -> None:
        if self._sleep_unsubscribe is not None:
            return
        listen: Callable[[Callable[[int], None]], Unsubscribe] | None = getattr(
            self.primary, "listen_vehicle_sleep_status", None
        )
        if listen is not None:
            self._sleep_unsubscribe = listen(self._on_sleep_status)

    def _on_sleep_status(self, status: int) -> None:
        if status == VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_AWAKE:
            self.set_awake(True)
        elif status == VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_ASLEEP:
            self.set_awake(False)

    def _queue_reads(self, names: list[str]) -> None:
        for name in names:
            # A request made while the same read runs is answered by that
            # read: its value reaches every callback registered by the time
            # it returns, so reading again straight after would only add
            # Bluetooth traffic. If that read fails, the next request retries.
            if name != self._running:
                self._pending[name] = None
        if self._pending and (self._worker is None or self._worker.done()):
            self._worker = asyncio.get_running_loop().create_task(
                self._run_reads(), name=f"{type(self).__name__} reads"
            )

    async def _run_reads(self) -> None:
        while self._pending:
            await self._queue.acquire(command=False)
            try:
                # Each read is its own turn, so a command that arrives during
                # one read runs before the next.
                if not self._pending:
                    continue
                name = next(iter(self._pending))
                del self._pending[name]
                registration = self._registrations.get(name)
                if registration is not None:
                    self._running = name
                    try:
                        await self._run_read(registration)
                    finally:
                        self._running = None
            finally:
                self._queue.release()

    async def _run_read(self, registration: _Registration) -> None:
        name = registration.read_type.name
        if not self._awake:
            LOGGER.debug("read=%s result=skipped reason=asleep", name)
            return
        primary: Any = self.primary
        try:
            if not await self.is_healthy():
                LOGGER.debug("read=%s result=skipped reason=unhealthy", name)
                return
            # Checks that never wake the car: VCSEC status first, then wait
            # for infotainment to answer a handshake. A wake broadcast arrives
            # seconds before infotainment finishes booting, so one handshake
            # straight away would fail and lose the read for this wake.
            status = await primary.vehicle_state()
            if (
                not isinstance(status, VehicleStatus)
                or status.vehicleSleepStatus
                != VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_AWAKE
            ):
                LOGGER.debug("read=%s result=skipped reason=status_not_awake", name)
                if (
                    isinstance(status, VehicleStatus)
                    and status.vehicleSleepStatus
                    == VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_ASLEEP
                ):
                    # Without this the car's next wake would not register as a
                    # change, and refresh requests would keep reading VCSEC
                    # status from a sleeping car.
                    self.set_awake(False)
                return
            await primary.wait_for_infotainment()
            value = await registration.read_type.read(primary)
        except _EXPECTED_READ_ERRORS as e:
            LOGGER.debug("read=%s result=error error=%s: %s", name, type(e).__name__, e)
            return
        except Exception:
            LOGGER.exception("read=%s result=error", name)
            return
        if value is None:
            LOGGER.debug("read=%s result=empty", name)
            return
        LOGGER.debug("read=%s result=success", name)
        for callback in list(registration.callbacks):
            try:
                callback(value)
            except (Exception, TeslaFleetError):
                LOGGER.exception("read=%s callback failed", name)
