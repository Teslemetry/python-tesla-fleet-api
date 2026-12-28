"""Tessie Fleet Telemetry WebSocket streaming client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Mapping
from http import HTTPStatus
from typing import Any, Self, cast

import aiohttp

from tesla_fleet_api.const import LOGGER
from tesla_fleet_api.exceptions import (
    Forbidden,
    InvalidToken,
    NotFound,
    TeslaFleetError,
)

STREAM_SERVER = "wss://streaming.tessie.com"

Unsubscribe = Callable[[], None]
_FATAL_CALLBACK_ERRORS = (KeyboardInterrupt, SystemExit)
_METADATA_KEYS = ("createdAt", "isResend", "vin")


def _dispatch(callback: Callable[..., None], *args: Any) -> None:
    try:
        callback(*args)
    except _FATAL_CALLBACK_ERRORS:
        raise
    except (Exception, TeslaFleetError):  # noqa: BLE001
        LOGGER.exception("Tessie stream listener callback failed")


def _terminal_close_error(reason: str) -> TeslaFleetError:
    lowered = reason.lower()
    if "vin" in lowered:
        return NotFound(data=reason or None)
    if "token" in lowered or "auth" in lowered:
        return InvalidToken(data=reason or None)
    return Forbidden(data=reason or None)


def decode_telemetry_value(raw: Mapping[str, Any]) -> Any:
    """Decode a Tesla Fleet Telemetry proto3 JSON Value object.

    Tesla Fleet Telemetry encodes each datum's ``value`` as a single-key proto3
    JSON ``oneof`` (for example ``{"doubleValue": 81.45}``,
    ``{"booleanValue": true}``, ``{"locationValue": {"latitude": ...,
    "longitude": ...}}``, ``{"shiftStateValue": "ShiftStateP"}``, or
    ``{"invalid": true}``).
    """
    if not raw or raw.get("invalid"):
        return None
    if "booleanValue" in raw:
        return bool(raw["booleanValue"])
    if "intValue" in raw:
        return int(raw["intValue"])
    if "longValue" in raw:
        return int(raw["longValue"])
    if "floatValue" in raw:
        return float(raw["floatValue"])
    if "doubleValue" in raw:
        return float(raw["doubleValue"])
    if "stringValue" in raw:
        return str(raw["stringValue"])
    for value in raw.values():
        return value
    return None


def decode_telemetry_data(items: Any) -> dict[str, Any]:
    """Decode a ``data`` list from a Tessie telemetry frame into ``{key: value}``."""
    decoded: dict[str, Any] = {}
    if not isinstance(items, list):
        return decoded
    for item in cast(list[Any], items):
        if not isinstance(item, Mapping):
            continue
        item_map = cast(Mapping[str, Any], item)
        key = item_map.get("key")
        if not isinstance(key, str) or not key:
            continue
        raw_value = item_map.get("value")
        if isinstance(raw_value, Mapping):
            raw_map = cast(Mapping[str, Any], raw_value)
            try:
                decoded[key] = decode_telemetry_value(raw_map)
            except (TypeError, ValueError):
                LOGGER.debug(
                    "Ignoring malformed Tessie telemetry value for %s: %r",
                    key,
                    raw_map,
                )
                continue
        else:
            decoded[key] = raw_value
    return decoded


class TessieStreamVehicle:
    """Per-VIN WebSocket telemetry stream and listener registry."""

    def __init__(self, stream: TessieStream, vin: str) -> None:
        self._stream = stream
        self.vin = vin
        self.values: dict[str, Any] = {}
        self.last_metadata: dict[str, Any] | None = None
        self._connected = False
        self._task: asyncio.Task[None] | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._stopped = False

        self._data_listeners: list[
            Callable[[dict[str, Any], dict[str, Any] | None], None]
        ] = []
        self._field_listeners: dict[str, list[Callable[[Any], None]]] = {}
        self._connectivity_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._alert_listeners: list[Callable[[list[dict[str, Any]]], None]] = []
        self._error_listeners: list[Callable[[list[dict[str, Any]]], None]] = []
        self._connection_listeners: list[Callable[[bool], None]] = []

    @property
    def connected(self) -> bool:
        """Return whether the WebSocket is currently connected."""
        return self._connected

    @property
    def running(self) -> bool:
        """Return whether the background receive task is running."""
        return self._task is not None and not self._task.done()

    def listen(
        self, callback: Callable[[dict[str, Any], dict[str, Any] | None], None]
    ) -> Unsubscribe:
        """Listen for every decoded telemetry data batch and frame metadata."""
        self._data_listeners.append(callback)

        def _unsub() -> None:
            if callback in self._data_listeners:
                self._data_listeners.remove(callback)

        return _unsub

    def listen_field(self, field: str, callback: Callable[[Any], None]) -> Unsubscribe:
        """Listen for updates to a single Fleet Telemetry field name."""
        listeners = self._field_listeners.setdefault(field, [])
        listeners.append(callback)

        def _unsub() -> None:
            current = self._field_listeners.get(field)
            if current and callback in current:
                current.remove(callback)
                if not current:
                    self._field_listeners.pop(field, None)

        return _unsub

    def listen_connectivity(
        self, callback: Callable[[dict[str, Any]], None]
    ) -> Unsubscribe:
        """Listen for vehicle connectivity events."""
        self._connectivity_listeners.append(callback)

        def _unsub() -> None:
            if callback in self._connectivity_listeners:
                self._connectivity_listeners.remove(callback)

        return _unsub

    def listen_alerts(
        self, callback: Callable[[list[dict[str, Any]]], None]
    ) -> Unsubscribe:
        """Listen for vehicle alert events."""
        self._alert_listeners.append(callback)

        def _unsub() -> None:
            if callback in self._alert_listeners:
                self._alert_listeners.remove(callback)

        return _unsub

    def listen_errors(
        self, callback: Callable[[list[dict[str, Any]]], None]
    ) -> Unsubscribe:
        """Listen for telemetry error events."""
        self._error_listeners.append(callback)

        def _unsub() -> None:
            if callback in self._error_listeners:
                self._error_listeners.remove(callback)

        return _unsub

    def listen_connection(self, callback: Callable[[bool], None]) -> Unsubscribe:
        """Listen for WebSocket connection state changes."""
        self._connection_listeners.append(callback)

        def _unsub() -> None:
            if callback in self._connection_listeners:
                self._connection_listeners.remove(callback)

        return _unsub

    def ingest(
        self,
        data: Mapping[str, Any],
        metadata: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Inject decoded field values directly into listeners."""
        if not data:
            return {}
        payload = dict(data)
        meta = dict(metadata) if metadata is not None else None
        self.values.update(payload)
        self.last_metadata = meta
        for data_cb in list(self._data_listeners):
            _dispatch(data_cb, payload, meta)
        for key, value in payload.items():
            listeners = self._field_listeners.get(key)
            if listeners:
                for field_cb in list(listeners):
                    _dispatch(field_cb, value)
        return payload

    def handle_message(self, message: Mapping[str, Any]) -> None:
        """Process one parsed JSON frame from the Tessie WebSocket."""
        if "data" in message:
            decoded = decode_telemetry_data(message["data"])
            if decoded:
                metadata = {
                    key: message[key] for key in _METADATA_KEYS if key in message
                }
                self.ingest(decoded, metadata=metadata or None)
        if isinstance(message.get("status"), str) and not any(
            key in message for key in ("data", "alerts", "errors")
        ):
            connectivity: dict[str, Any] = dict(message)
            for conn_cb in list(self._connectivity_listeners):
                _dispatch(conn_cb, connectivity)
        raw_alerts = message.get("alerts")
        if isinstance(raw_alerts, list):
            alerts: list[dict[str, Any]] = [
                cast(dict[str, Any], a)
                for a in cast(list[Any], raw_alerts)
                if isinstance(a, dict)
            ]
            if alerts:
                for alert_cb in list(self._alert_listeners):
                    _dispatch(alert_cb, alerts)
        raw_errors = message.get("errors")
        if isinstance(raw_errors, list):
            errors: list[dict[str, Any]] = [
                cast(dict[str, Any], e)
                for e in cast(list[Any], raw_errors)
                if isinstance(e, dict)
            ]
            if errors:
                for error_cb in list(self._error_listeners):
                    _dispatch(error_cb, errors)

    def _set_connected(self, state: bool) -> None:
        if self._connected == state:
            return
        self._connected = state
        for callback in list(self._connection_listeners):
            _dispatch(callback, state)

    def start(self) -> asyncio.Task[None]:
        """Start the background WebSocket task if not already running."""
        if self._task is not None and not self._task.done():
            return self._task
        self._stopped = False
        self._task = asyncio.create_task(self._run(), name=f"tessie_stream_{self.vin}")
        return self._task

    async def async_stop(self) -> None:
        """Stop the background WebSocket task and close the socket."""
        self._stopped = True
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._set_connected(False)

    async def _run(self) -> None:
        url = f"{self._stream.server.rstrip('/')}/{self.vin}"
        headers = {"Authorization": f"Bearer {self._stream.access_token}"}
        backoff = self._stream.initial_backoff

        while not self._stopped:
            connected_at: float | None = None
            clean_close = False
            was_stable = False
            try:
                async with self._stream.session.ws_connect(
                    url,
                    headers=headers,
                    heartbeat=self._stream.heartbeat,
                ) as ws:
                    self._ws = ws
                    connected_at = asyncio.get_running_loop().time()
                    self._set_connected(True)
                    LOGGER.debug("Connected to Tessie stream for %s", self.vin)

                    while True:
                        msg = await ws.receive()
                        if msg.type is aiohttp.WSMsgType.TEXT:
                            LOGGER.debug(
                                "Tessie stream frame for %s: %s", self.vin, msg.data
                            )
                            try:
                                payload = json.loads(msg.data)
                            except ValueError:
                                LOGGER.debug(
                                    "Ignoring non-JSON Tessie stream frame for %s: %s",
                                    self.vin,
                                    msg.data,
                                )
                                continue
                            if isinstance(payload, Mapping):
                                self.handle_message(cast(Mapping[str, Any], payload))
                        elif msg.type is aiohttp.WSMsgType.ERROR:
                            LOGGER.debug(
                                "Tessie stream WebSocket error for %s: %s",
                                self.vin,
                                ws.exception(),
                            )
                            break
                        elif msg.type is aiohttp.WSMsgType.CLOSE:
                            reason = msg.extra if isinstance(msg.extra, str) else ""
                            if msg.data == aiohttp.WSCloseCode.POLICY_VIOLATION:
                                terminal_err = _terminal_close_error(reason)
                                LOGGER.error(
                                    "Tessie stream closed for %s (code %s: %s)",
                                    self.vin,
                                    msg.data,
                                    reason or "policy violation",
                                )
                                self._set_connected(False)
                                if self._stream.on_auth_error is not None:
                                    _dispatch(self._stream.on_auth_error, terminal_err)
                                return
                            LOGGER.debug(
                                "Tessie stream closed for %s (code %s%s)",
                                self.vin,
                                msg.data,
                                f": {reason}" if reason else "",
                            )
                            clean_close = msg.data in (
                                None,
                                0,
                                aiohttp.WSCloseCode.OK,
                                aiohttp.WSCloseCode.GOING_AWAY,
                            )
                            break
                        elif msg.type in (
                            aiohttp.WSMsgType.CLOSING,
                            aiohttp.WSMsgType.CLOSED,
                        ):
                            LOGGER.debug(
                                "Tessie stream closed for %s (%s)",
                                self.vin,
                                msg.type.name,
                            )
                            clean_close = msg.type is aiohttp.WSMsgType.CLOSED
                            break
            except asyncio.CancelledError:
                raise
            except aiohttp.WSServerHandshakeError as err:
                if err.status in (
                    HTTPStatus.UNAUTHORIZED,
                    HTTPStatus.FORBIDDEN,
                    HTTPStatus.NOT_FOUND,
                ):
                    if err.status == HTTPStatus.UNAUTHORIZED:
                        auth_err: TeslaFleetError = InvalidToken(status=err.status)
                    elif err.status == HTTPStatus.FORBIDDEN:
                        auth_err = Forbidden(status=err.status)
                    else:
                        auth_err = NotFound(status=err.status)
                    LOGGER.error(
                        "Tessie stream rejected for %s (HTTP %s)",
                        self.vin,
                        err.status,
                    )
                    self._set_connected(False)
                    if self._stream.on_auth_error is not None:
                        _dispatch(self._stream.on_auth_error, auth_err)
                    return
                LOGGER.debug(
                    "Tessie stream handshake failed for %s (HTTP %s); retrying in %.1fs",
                    self.vin,
                    err.status,
                    backoff,
                )
            except (aiohttp.ClientError, TimeoutError, OSError) as err:
                LOGGER.debug(
                    "Tessie stream disconnected for %s (%s); retrying in %.1fs",
                    self.vin,
                    err,
                    backoff,
                )
            finally:
                was_stable = (
                    connected_at is not None
                    and asyncio.get_running_loop().time() - connected_at
                    >= self._stream.backoff_reset_delay
                )
                if was_stable:
                    backoff = self._stream.initial_backoff
                self._ws = None
                self._set_connected(False)

            if self._stopped:
                break
            if clean_close and was_stable:
                continue
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, self._stream.max_backoff)


class TessieStream:
    """Manager for Tessie Fleet Telemetry WebSocket connections."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        access_token: str,
        server: str = STREAM_SERVER,
        *,
        heartbeat: float = 30.0,
        initial_backoff: float = 1.0,
        max_backoff: float = 60.0,
        backoff_reset_delay: float = 10.0,
        on_auth_error: Callable[[TeslaFleetError], None] | None = None,
    ) -> None:
        self.session = session
        self.access_token = access_token
        self.server = server
        self.heartbeat = heartbeat
        self.initial_backoff = initial_backoff
        self.max_backoff = max_backoff
        self.backoff_reset_delay = backoff_reset_delay
        self.on_auth_error = on_auth_error
        self.vehicles: dict[str, TessieStreamVehicle] = {}

    def get_vehicle(self, vin: str) -> TessieStreamVehicle:
        """Return (creating if needed) the stream handle for ``vin``."""
        if vin not in self.vehicles:
            self.vehicles[vin] = TessieStreamVehicle(self, vin)
        return self.vehicles[vin]

    def start(self) -> None:
        """Start streaming tasks for all registered vehicles."""
        for vehicle in self.vehicles.values():
            vehicle.start()

    async def async_close(self) -> None:
        """Stop all vehicle streams cleanly."""
        await asyncio.gather(
            *(vehicle.async_stop() for vehicle in self.vehicles.values()),
            return_exceptions=False,
        )

    async def __aenter__(self) -> Self:
        self.start()
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.async_close()
