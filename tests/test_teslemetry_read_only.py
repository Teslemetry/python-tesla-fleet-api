"""Tests for read-only Teslemetry vehicles."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import ClosureState, Method, SeatHeaterLevel
from tesla_fleet_api.exceptions import ReadOnlyError
from tesla_fleet_api.teslemetry import Teslemetry
from tesla_fleet_api.teslemetry.vehicle import TeslemetryVehicle

VIN = "5YJ3E1EA1JF000001"


class TeslemetryReadOnlyVehicleTests(IsolatedAsyncioTestCase):
    def create_client(self) -> tuple[Teslemetry, AsyncMock]:
        client = Teslemetry(MagicMock(), "token")
        request = AsyncMock(return_value={"response": {"result": True}})
        client._request = request  # pyright: ignore[reportAttributeAccessIssue]
        return client, request

    async def test_same_vin_objects_keep_independent_access(self) -> None:
        client, request = self.create_client()
        monitor = client.vehicles.create(VIN, read_only=True)
        controller = client.vehicles.create(VIN)

        self.assertTrue(monitor.read_only)
        self.assertFalse(controller.read_only)
        self.assertIs(client.vehicles[VIN], controller)
        with self.assertRaises(AttributeError):
            monitor.read_only = False  # pyright: ignore[reportAttributeAccessIssue]

        with self.assertRaises(ReadOnlyError):
            await monitor.closure(front_trunk=ClosureState.OPEN)
        request.assert_not_called()

        await controller.open_rear_trunk()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/closure",
            json={"rearTrunk": ClosureState.OPEN.value},
        )

    async def test_direct_constructor_is_read_only(self) -> None:
        client, request = self.create_client()
        vehicle = TeslemetryVehicle(client, VIN, read_only=True)
        self.assertTrue(vehicle.read_only)
        with self.assertRaises(ReadOnlyError):
            await vehicle.set_tent_mode(True)
        request.assert_not_called()

    async def test_rejects_writes_before_request(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.create(VIN, read_only=True)
        for name, invoke in (
            ("closure", lambda: vehicle.closure(tonneau=ClosureState.OPEN)),
            ("delegated closure", vehicle.open_rear_trunk),
            ("seat heater", lambda: vehicle.seat_heater(SeatHeaterLevel.HIGH)),
            ("charge on solar", lambda: vehicle.charge_on_solar(enabled=True)),
            ("dashcam save", vehicle.dashcam_save),
            ("play video", lambda: vehicle.play_video("https://example.com")),
            ("clear pin", lambda: vehicle.clear_pin_to_drive("1234")),
            ("remove key", vehicle.remove_key),
            ("zone lights", lambda: vehicle.set_front_zone_lights(1)),
            ("parental controls", lambda: vehicle.parental_controls(True, "1234")),
            ("tariff update", vehicle.trigger_rate_tariff_update),
            ("calendar sync", lambda: vehicle.upcoming_calendar_entries("[]")),
            ("server-side polling post", lambda: vehicle.server_side_polling(True)),
            ("server-side polling delete", lambda: vehicle.server_side_polling(False)),
            ("inherited command", vehicle.door_lock),
            ("inherited wake", vehicle.wake_up),
            ("signed command", lambda: vehicle.signed_command("payload")),
        ):
            with self.subTest(name=name):
                with self.assertRaises(ReadOnlyError):
                    await invoke()
                request.assert_not_called()

    async def test_allows_reads(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.create(VIN, read_only=True)

        self.assertEqual(await vehicle.data_refresh(), {"response": {"result": True}})
        request.assert_awaited_with(Method.GET, f"api/refresh/{VIN}")

        await vehicle.telemetry(topics=["state"], cursor=7)
        request.assert_awaited_with(
            Method.GET,
            f"api/1/vehicles/{VIN}/telemetry",
            params={"topics": "state", "cursor": 7},
        )

        await vehicle.get_charge_on_solar()
        request.assert_awaited_with(
            Method.GET,
            f"api/1/vehicles/{VIN}/custom_command/charge_on_solar",
        )

        await vehicle.server_side_polling()
        request.assert_awaited_with(Method.GET, f"api/auto/{VIN}")

        await vehicle.ping()
        request.assert_awaited_with(
            Method.POST, f"api/1/vehicles/{VIN}/custom_command/ping"
        )
        await vehicle.get_nearby_charging_sites(count=2)
        request.assert_awaited_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/get_nearby_charging_sites",
            json={"count": 2},
        )
        await vehicle.get_rate_tariff()
        request.assert_awaited_with(
            Method.POST, f"api/1/vehicles/{VIN}/custom_command/get_rate_tariff"
        )
