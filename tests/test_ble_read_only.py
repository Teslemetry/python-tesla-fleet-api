"""Read-only BLE vehicle regression tests."""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

from tesla_fleet_api import TeslaBluetooth, TeslaFleetApi
from tesla_fleet_api.const import BluetoothConfirmation
from tesla_fleet_api.exceptions import BluetoothTimeout, ReadOnlyError
from tesla_protocol.command.vehicle_pb2 import ChargeState, VehicleData
from tesla_protocol.command.vcsec_pb2 import (
    VehicleSleepStatus_E,
    VehicleStatus,
)

from ble_mocked_transport import (
    MockedBleTransportTestCase,
    infotainment_action_ok_reply,
    infotainment_vehicle_data_reply,
    vcsec_vehicle_status_reply,
)


class ReadOnlyBleTests(MockedBleTransportTestCase):
    def test_read_only_factories(self) -> None:
        local = TeslaBluetooth()
        fleet = TeslaFleetApi(MagicMock(), "token", server="https://example.invalid")
        for factory in (
            local.vehicles.create,
            local.vehicles.createBluetooth,
            fleet.vehicles.createBluetooth,
        ):
            with self.subTest(factory=factory):
                self.assertFalse(factory(self.VIN, key=False).read_only)
                monitor = factory(self.VIN, key=False, read_only=True)
                self.assertTrue(monitor.read_only)

    async def test_rejects_mutations_before_any_io(self) -> None:
        cases: list[tuple[str, BluetoothConfirmation, Any]] = [
            ("ble door", "ack", lambda v: v.open_front_driver_door()),
            ("vcsec command", "ack", lambda v: v.charge_port_door_close()),
            ("infotainment command", "ack", lambda v: v.adjust_volume(5.0)),
            ("optimistic vcsec", "optimistic", lambda v: v.door_lock()),
            ("optimistic infotainment", "optimistic", lambda v: v.adjust_volume(5.0)),
            ("charge port ack", "ack", lambda v: v.charge_port_door_open()),
            ("charge port verify", "verify", lambda v: v.charge_port_door_open()),
            ("wake", "ack", lambda v: v.wake_up()),
            ("wake wait", "ack", lambda v: v.wake_up(wait=True, timeout=0)),
            ("pair", "ack", lambda v: v.pair(timeout=0, poll_interval=0.01)),
        ]
        for name, confirmation, invoke in cases:
            with self.subTest(name=name):
                vehicle, send = self.make_vehicle(
                    confirmation=confirmation, read_only=True
                )
                send.side_effect = AssertionError("unexpected BLE I/O")
                with self.assertRaises(ReadOnlyError):
                    await invoke(vehicle)
                send.assert_not_awaited()
                connect = cast(AsyncMock, getattr(vehicle, "connect_if_needed"))
                connect.assert_not_awaited()

    async def test_allows_reads_and_non_mutating_requests(self) -> None:
        vehicle, send = self.make_vehicle(read_only=True)

        send.return_value = infotainment_vehicle_data_reply(
            VehicleData(charge_state=ChargeState(battery_level=42))
        )
        state = await vehicle.charge_state()
        self.assertEqual(state.battery_level, 42)
        send.assert_awaited_once()

        send.reset_mock()
        send.return_value = vcsec_vehicle_status_reply(
            VehicleStatus(
                vehicleSleepStatus=VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_AWAKE
            )
        )
        status = await vehicle.vehicle_state()
        self.assertEqual(
            status.vehicleSleepStatus,
            VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_AWAKE,
        )
        send.assert_awaited_once()

        send.reset_mock()
        send.return_value = infotainment_action_ok_reply()
        result = await vehicle.ping()
        self.assertTrue(result["response"]["result"])
        send.assert_awaited_once()

    async def test_read_only_read_never_implicitly_wakes_vehicle(self) -> None:
        vehicle, send = self.make_vehicle(read_only=True)
        wake = AsyncMock()
        with (
            patch.object(
                vehicle,
                "_ensure_handshake",
                AsyncMock(side_effect=BluetoothTimeout()),
            ),
            patch.object(
                vehicle,
                "_sleep_status",
                AsyncMock(
                    return_value=VehicleSleepStatus_E.VEHICLE_SLEEP_STATUS_ASLEEP
                ),
            ),
            patch.object(vehicle, "_wake_for_command", wake),
        ):
            with self.assertRaises(BluetoothTimeout):
                await vehicle.ping()
        wake.assert_not_awaited()
        send.assert_not_awaited()
