"""Tests for read-only Tessie vehicles."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.exceptions import ReadOnlyError
from tesla_fleet_api.tessie import Tessie

VIN = "5YJXCAE43LF123456"


class TessieReadOnlyVehicleTests(IsolatedAsyncioTestCase):
    def create_client(self) -> tuple[Tessie, AsyncMock]:
        client = Tessie(MagicMock(), "token")
        request = AsyncMock(return_value={"result": True})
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
            await monitor.unlock()
        request.assert_not_called()

        await controller.unlock()
        request.assert_awaited_once_with(
            Method.POST,
            f"{VIN}/command/unlock",
            params={"wait_for_completion": True, "max_attempts": 3},
        )

    async def test_rejects_writes_before_request(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.create(VIN, read_only=True)
        for name, invoke in (
            ("wake", vehicle.wake),
            ("delete telemetry", vehicle.delete_fleet_telemetry_config),
            ("update plate", lambda: vehicle.update_plate("ABC1234")),
            ("tag drive", lambda: vehicle.set_drive_tag(drives=[1], tag="commute")),
            ("set roles", lambda: vehicle.set_roles(role="SUBSCRIPTION")),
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

        self.assertEqual(await vehicle.state(), request.return_value)
        request.assert_awaited_with(
            Method.GET, f"{VIN}/state", params={"use_cache": True}
        )
        await vehicle.states(start=1700000000)
        self.assertEqual(request.await_args.args, (Method.GET, f"{VIN}/states"))
        await vehicle.get_fleet_telemetry_config()
        request.assert_awaited_with(Method.GET, f"{VIN}/fleet_telemetry_config")

        await vehicle.fleet_status([VIN])
        request.assert_awaited_with(
            Method.POST, "api/1/vehicles/fleet_status", json={"vins": [VIN]}
        )
