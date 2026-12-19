"""VehicleRouter's per-car queue for routed calls and registered Bluetooth reads.

Intent (approved plan for a generic Bluetooth read capability): every routed
command and every registered read for one car runs one at a time; commands run
in arrival order and go ahead of waiting reads; a running read always
finishes; a read runs only on a car that is awake, in range and answering; its
callback gets only successfully decoded values.

Intent (the owner's ruling "We need coordinators to refresh"): a read runs on
every wake and again each time a coordinator requests it while the car is
awake, queued behind commands, never more than once at a time per read type.

The car is the mocked BLE transport: ``_send`` is replaced by ``FakeCar.send``,
which logs each message by what it asks for and can hold a reply open until a
test releases it.
"""

from __future__ import annotations

import asyncio
from typing import Any

from tesla_protocol.command.car_server_pb2 import (
    Action,
    ActionStatus,
    ChargeOnSolarFeature,
    GetChargeOnSolarFeatureResponse,
    OperationStatus_E,
    Response,
)
from tesla_protocol.command.universal_message_pb2 import (
    Destination,
    Domain,
    RoutableMessage,
)
from tesla_protocol.command.vcsec_pb2 import (
    FromVCSECMessage,
    RKEAction_E,
    UnsignedMessage,
    VehicleSleepStatus_E,
    VehicleStatus,
)

from ble_mocked_transport import (
    MockedBleTransportTestCase,
    decrypt_sent_command,
    infotainment_action_ok_reply,
    vcsec_ok_reply,
    vcsec_vehicle_status_reply,
)
from tesla_fleet_api.exceptions import BluetoothTimeout
from tesla_fleet_api.router import (
    CHARGE_ON_SOLAR,
    ChargeOnSolar,
    VehicleRead,
    VehicleRouter,
)
from tesla_fleet_api.tesla.vehicle.bluetooth import VehicleBluetooth

AWAKE = VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_AWAKE
ASLEEP = VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_ASLEEP

# Labels FakeCar gives each message, by the request it carries.
STATUS = "status"
HANDSHAKE = "handshake"
SOLAR = "getChargeOnSolarFeatureRequest"
FLASH = "vehicleControlFlashLightsAction"
HONK = "vehicleControlHonkHornAction"
LOCK = "RKEAction"
WAKE = "wake"


def charge_on_solar_reply(
    response: GetChargeOnSolarFeatureResponse | None,
    result: OperationStatus_E.ValueType = OperationStatus_E.OPERATIONSTATUS_OK,
) -> RoutableMessage:
    body = Response(actionStatus=ActionStatus(result=result))
    if response is not None:
        body.getChargeOnSolarFeatureResponse.CopyFrom(response)
    return RoutableMessage(
        from_destination=Destination(domain=Domain.DOMAIN_INFOTAINMENT),
        protobuf_message_as_bytes=body.SerializeToString(),
    )


SOLAR_ON_50 = charge_on_solar_reply(
    GetChargeOnSolarFeatureResponse(
        charge_on_solar=ChargeOnSolarFeature(
            enabled=True, lower_charge_limit=50.0, upper_charge_limit=80.0
        )
    )
)


def status_broadcast(sleep_status: VehicleSleepStatus_E.ValueType) -> RoutableMessage:
    body = FromVCSECMessage(
        vehicleStatus=VehicleStatus(vehicleSleepStatus=sleep_status)
    )
    return RoutableMessage(
        from_destination=Destination(domain=Domain.DOMAIN_VEHICLE_SECURITY),
        protobuf_message_as_bytes=body.SerializeToString(),
    )


class FakeCar:
    """Answers the mocked ``_send`` and records what reached the car, in order."""

    def __init__(self, vehicle: VehicleBluetooth[Any]) -> None:
        self.vehicle = vehicle
        self.log: list[tuple[str, str]] = []
        self.sleep_status: VehicleSleepStatus_E.ValueType = AWAKE
        self.solar_reply: RoutableMessage | BaseException = SOLAR_ON_50
        self.holds: dict[str, asyncio.Event] = {}
        self.started: dict[str, asyncio.Event] = {}
        # Infotainment handshakes that go unanswered before it has booted.
        self.unanswered_handshakes = 0

    def hold(self, label: str) -> asyncio.Event:
        """Keep the reply to ``label`` open until the returned event is set."""
        self.holds[label] = asyncio.Event()
        self.started[label] = asyncio.Event()
        return self.holds[label]

    def label(self, msg: RoutableMessage) -> str:
        if msg.HasField("session_info_request"):
            return HANDSHAKE
        plaintext = decrypt_sent_command(self.vehicle, msg)
        if msg.to_destination.domain == Domain.DOMAIN_VEHICLE_SECURITY:
            unsigned = UnsignedMessage.FromString(plaintext)
            if unsigned.RKEAction == RKEAction_E.RKE_ACTION_WAKE_VEHICLE:
                return WAKE
            if unsigned.HasField("InformationRequest"):
                return STATUS
            return unsigned.ListFields()[0][0].name
        action = Action.FromString(plaintext).vehicleAction
        return action.ListFields()[0][0].name

    async def send(self, msg: RoutableMessage, *args: Any, **kwargs: Any) -> Any:
        label = self.label(msg)
        self.log.append(("start", label))
        if label in self.holds:
            self.started[label].set()
            await self.holds[label].wait()
        self.log.append(("end", label))
        if label == HANDSHAKE and self.unanswered_handshakes > 0:
            self.unanswered_handshakes -= 1
            # Stands in for the probe's own timeout, which lets other tasks run.
            await asyncio.sleep(0.01)
            raise BluetoothTimeout()
        if label == HANDSHAKE:
            return None
        if label == STATUS:
            return vcsec_vehicle_status_reply(
                VehicleStatus(vehicleSleepStatus=self.sleep_status)
            )
        if label == SOLAR:
            if isinstance(self.solar_reply, BaseException):
                raise self.solar_reply
            return self.solar_reply
        if label == LOCK:
            return vcsec_ok_reply()
        return infotainment_action_ok_reply()

    def sent(self) -> list[str]:
        return [label for event, label in self.log if event == "start"]


class Cloud:
    """A cloud fallback that must never be reached while the primary answers."""

    async def flash_lights(self) -> dict[str, Any]:
        raise AssertionError("cloud reached")

    async def honk_horn(self) -> dict[str, Any]:
        raise AssertionError("cloud reached")

    async def door_lock(self) -> dict[str, Any]:
        raise AssertionError("cloud reached")


class VehicleRouterQueueTestCase(MockedBleTransportTestCase):
    def make_router(
        self, **router_kwargs: Any
    ) -> tuple[VehicleRouter[VehicleBluetooth[Any], Cloud], FakeCar, list[Any]]:
        vehicle, send = self.make_vehicle()
        car = FakeCar(vehicle)
        send.side_effect = car.send
        router = VehicleRouter(vehicle, Cloud(), **router_kwargs)
        values: list[Any] = []
        router.register_read(CHARGE_ON_SOLAR, values.append)
        return router, car, values

    async def settle(self, router: VehicleRouter[Any, Any]) -> None:
        """Let queued work start, then wait for the read worker to finish."""
        for _ in range(10):
            await asyncio.sleep(0)
        worker = getattr(router, "_worker")
        if worker is not None:
            await asyncio.wait_for(worker, 1)

    def assert_no_overlap(self, car: FakeCar) -> None:
        events = [event for event, _ in car.log]
        self.assertEqual(events, ["start", "end"] * (len(events) // 2), car.log)


class CommandsAndReadsTakeTurns(VehicleRouterQueueTestCase):
    async def test_command_behind_running_read_runs_after_it(self) -> None:
        router, car, values = self.make_router()
        release_read = car.hold(SOLAR)
        router.set_awake(True)
        await asyncio.wait_for(car.started[SOLAR].wait(), 1)

        command = asyncio.create_task(router.flash_lights())
        for _ in range(10):
            await asyncio.sleep(0)
        self.assertNotIn(FLASH, car.sent())

        release_read.set()
        result = await asyncio.wait_for(command, 1)
        await self.settle(router)

        self.assertEqual(result, {"response": {"result": True, "reason": ""}})
        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR, FLASH])
        self.assert_no_overlap(car)
        self.assertEqual(values, [ChargeOnSolar(enabled=True, lower_charge_limit=50.0)])

    async def test_command_goes_ahead_of_a_waiting_read(self) -> None:
        router, car, values = self.make_router()
        release_first = car.hold(FLASH)
        first = asyncio.create_task(router.flash_lights())
        await asyncio.wait_for(car.started[FLASH].wait(), 1)

        router.set_awake(True)
        await asyncio.sleep(0)
        second = asyncio.create_task(router.honk_horn())
        await asyncio.sleep(0)

        release_first.set()
        await asyncio.wait_for(asyncio.gather(first, second), 1)
        await self.settle(router)

        self.assertEqual(car.sent(), [FLASH, HONK, STATUS, HANDSHAKE, SOLAR])
        self.assert_no_overlap(car)
        self.assertEqual(len(values), 1)

    async def test_commands_run_one_at_a_time_in_arrival_order(self) -> None:
        router, car, _ = self.make_router()
        release_first = car.hold(FLASH)
        tasks = [asyncio.create_task(router.flash_lights())]
        await asyncio.wait_for(car.started[FLASH].wait(), 1)
        tasks.append(asyncio.create_task(router.door_lock()))
        await asyncio.sleep(0)
        tasks.append(asyncio.create_task(router.honk_horn()))
        await asyncio.sleep(0)

        release_first.set()
        await asyncio.wait_for(asyncio.gather(*tasks), 1)

        self.assertEqual(car.sent(), [FLASH, LOCK, HONK])
        self.assert_no_overlap(car)

    async def test_turn_holds_the_queue_and_allows_routed_calls_inside(self) -> None:
        router, car, values = self.make_router()
        async with router.turn():
            router.set_awake(True)
            await router.honk_horn()
            for _ in range(10):
                await asyncio.sleep(0)
            self.assertEqual(car.sent(), [HONK])
        await self.settle(router)

        self.assertEqual(car.sent(), [HONK, STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 1)


class ReadsNeverReachASleepingOrAbsentCar(VehicleRouterQueueTestCase):
    async def test_no_read_before_the_router_knows_the_car_is_awake(self) -> None:
        router, car, values = self.make_router()
        router.request_reads()
        await self.settle(router)

        self.assertEqual(car.sent(), [])
        self.assertEqual(values, [])

    async def test_no_read_when_out_of_range(self) -> None:
        router, car, values = self.make_router(health=False)
        router.set_awake(True)
        await self.settle(router)
        router.request_reads()
        await self.settle(router)

        self.assertEqual(car.sent(), [])
        self.assertEqual(values, [])

    async def test_status_asleep_stops_before_infotainment(self) -> None:
        router, car, values = self.make_router()
        car.sleep_status = ASLEEP
        router.set_awake(True)
        await self.settle(router)
        router.request_reads()
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS])
        self.assertEqual(values, [])
        self.assertFalse(router.awake)

    async def test_wake_after_status_asleep_runs_the_read(self) -> None:
        router, car, values = self.make_router()
        car.sleep_status = ASLEEP
        router.set_awake(True)
        await self.settle(router)

        car.sleep_status = AWAKE
        router.set_awake(True)
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 1)


class FailedRepliesCallNothing(VehicleRouterQueueTestCase):
    async def assert_no_callback(self, reply: RoutableMessage | BaseException) -> None:
        router, car, values = self.make_router()
        car.solar_reply = reply
        router.set_awake(True)
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(values, [])

    async def test_refused_request(self) -> None:
        await self.assert_no_callback(
            charge_on_solar_reply(
                GetChargeOnSolarFeatureResponse(
                    charge_on_solar=ChargeOnSolarFeature(enabled=True)
                ),
                result=OperationStatus_E.OPERATIONSTATUS_ERROR,
            )
        )

    async def test_reply_without_charge_on_solar_response(self) -> None:
        await self.assert_no_callback(charge_on_solar_reply(None))

    async def test_response_without_charge_on_solar_field(self) -> None:
        await self.assert_no_callback(
            charge_on_solar_reply(GetChargeOnSolarFeatureResponse())
        )

    async def test_timeout(self) -> None:
        await self.assert_no_callback(BluetoothTimeout())


class ReadsWaitForInfotainmentToBoot(VehicleRouterQueueTestCase):
    """A wake broadcast arrives 4-16s before infotainment answers (OBSERVATIONS.md)."""

    async def test_read_started_by_a_wake_waits_for_infotainment(self) -> None:
        router, car, values = self.make_router()
        car.unanswered_handshakes = 3

        router.primary._on_message(status_broadcast(AWAKE))  # pyright: ignore[reportPrivateUsage]
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS] + [HANDSHAKE] * 4 + [SOLAR])
        self.assertEqual(values, [ChargeOnSolar(enabled=True, lower_charge_limit=50.0)])

    async def test_infotainment_that_never_answers_gets_no_read(self) -> None:
        router, car, values = self.make_router()
        setattr(router.primary, "_infotainment_boot_timeout", 0.05)
        car.unanswered_handshakes = 1000
        router.set_awake(True)
        await asyncio.wait_for(self.wait_for_label(car, HANDSHAKE), 1)
        command = asyncio.create_task(router.door_lock())

        await asyncio.wait_for(command, 1)
        await self.settle(router)

        sent = car.sent()
        self.assertNotIn(SOLAR, sent)
        self.assertNotIn(WAKE, sent)
        self.assertEqual(sent[-1], LOCK)
        self.assertEqual(sent.count(LOCK), 1)
        self.assertEqual(values, [])

    async def wait_for_label(self, car: FakeCar, label: str) -> None:
        while label not in car.sent():
            await asyncio.sleep(0)


async def read_sleep_status(vehicle: Any) -> int | None:
    status = await vehicle.vehicle_state()
    return status.vehicleSleepStatus if isinstance(status, VehicleStatus) else None


SLEEP_STATUS: VehicleRead[int] = VehicleRead("sleep_status", read_sleep_status)


class CoordinatorsRefreshReads(VehicleRouterQueueTestCase):
    async def test_each_request_while_awake_reads_again(self) -> None:
        router, car, values = self.make_router()
        router.set_awake(True)
        await self.settle(router)
        router.request_reads()
        await self.settle(router)
        router.request_reads(CHARGE_ON_SOLAR)
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR] * 3)
        self.assertEqual(
            values, [ChargeOnSolar(enabled=True, lower_charge_limit=50.0)] * 3
        )

    async def test_refresh_waits_behind_commands(self) -> None:
        router, car, values = self.make_router()
        router.set_awake(True)
        await self.settle(router)
        release_flash = car.hold(FLASH)
        flash = asyncio.create_task(router.flash_lights())
        await asyncio.wait_for(car.started[FLASH].wait(), 1)

        router.request_reads()
        await asyncio.sleep(0)
        honk = asyncio.create_task(router.honk_horn())
        await asyncio.sleep(0)
        release_flash.set()
        await asyncio.wait_for(asyncio.gather(flash, honk), 1)
        await self.settle(router)

        self.assertEqual(
            car.sent(),
            [STATUS, HANDSHAKE, SOLAR, FLASH, HONK, STATUS, HANDSHAKE, SOLAR],
        )
        self.assert_no_overlap(car)
        self.assertEqual(len(values), 2)

    async def test_command_during_a_refresh_read_runs_after_it(self) -> None:
        router, car, values = self.make_router()
        router.set_awake(True)
        await self.settle(router)
        release_read = car.hold(SOLAR)
        router.request_reads()
        await asyncio.wait_for(car.started[SOLAR].wait(), 1)

        command = asyncio.create_task(router.flash_lights())
        for _ in range(10):
            await asyncio.sleep(0)
        self.assertNotIn(FLASH, car.sent())

        release_read.set()
        await asyncio.wait_for(command, 1)
        await self.settle(router)

        self.assertEqual(
            car.sent(), [STATUS, HANDSHAKE, SOLAR, STATUS, HANDSHAKE, SOLAR, FLASH]
        )
        self.assert_no_overlap(car)
        self.assertEqual(len(values), 2)

    async def test_request_names_only_the_reads_to_run(self) -> None:
        router, car, values = self.make_router()
        statuses: list[int] = []
        router.register_read(SLEEP_STATUS, statuses.append)
        router.set_awake(True)
        await self.settle(router)
        self.assertEqual(
            car.sent(), [STATUS, HANDSHAKE, SOLAR, STATUS, HANDSHAKE, STATUS]
        )

        router.request_reads(CHARGE_ON_SOLAR)
        await self.settle(router)

        self.assertEqual(car.sent()[6:], [STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 2)
        self.assertEqual(statuses, [AWAKE])

    async def test_unregistered_read_type_is_ignored(self) -> None:
        router, car, values = self.make_router()
        router.set_awake(True)
        await self.settle(router)
        lookalike = VehicleRead("charge_on_solar", read_sleep_status)

        router.request_reads(lookalike)
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 1)

    async def test_repeat_awake_broadcast_is_not_a_new_wake(self) -> None:
        router, car, values = self.make_router()
        vehicle = router.primary

        vehicle._on_message(status_broadcast(AWAKE))  # pyright: ignore[reportPrivateUsage]
        await self.settle(router)
        vehicle._on_message(status_broadcast(AWAKE))  # pyright: ignore[reportPrivateUsage]
        await self.settle(router)
        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR])

        vehicle._on_message(status_broadcast(ASLEEP))  # pyright: ignore[reportPrivateUsage]
        router.request_reads()
        await self.settle(router)
        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR])

        vehicle._on_message(status_broadcast(AWAKE))  # pyright: ignore[reportPrivateUsage]
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR] * 2)
        self.assertEqual(len(values), 2)


class RefreshRequestsDoNotPileUp(VehicleRouterQueueTestCase):
    async def test_request_during_a_read_is_answered_by_it(self) -> None:
        router, car, values = self.make_router()
        release_read = car.hold(SOLAR)
        router.set_awake(True)
        await asyncio.wait_for(car.started[SOLAR].wait(), 1)

        later: list[ChargeOnSolar] = []
        router.request_reads()
        router.register_read(CHARGE_ON_SOLAR, later.append)
        release_read.set()
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 1)
        self.assertEqual(len(later), 1)

    async def test_requests_while_a_read_waits_queue_it_once(self) -> None:
        router, car, values = self.make_router()
        release_flash = car.hold(FLASH)
        flash = asyncio.create_task(router.flash_lights())
        await asyncio.wait_for(car.started[FLASH].wait(), 1)

        router.set_awake(True)
        router.request_reads()
        router.request_reads(CHARGE_ON_SOLAR)
        release_flash.set()
        await asyncio.wait_for(flash, 1)
        await self.settle(router)

        self.assertEqual(car.sent(), [FLASH, STATUS, HANDSHAKE, SOLAR])
        self.assertEqual(len(values), 1)

    async def test_request_reads_retries_a_read_that_failed(self) -> None:
        router, car, values = self.make_router()
        car.solar_reply = BluetoothTimeout()
        router.set_awake(True)
        await self.settle(router)
        self.assertEqual(values, [])

        car.solar_reply = SOLAR_ON_50
        router.request_reads()
        await self.settle(router)

        self.assertEqual(car.sent(), [STATUS, HANDSHAKE, SOLAR] * 2)
        self.assertEqual(values, [ChargeOnSolar(enabled=True, lower_charge_limit=50.0)])
