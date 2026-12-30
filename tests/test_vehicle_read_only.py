"""Read-only Fleet API and signed-command vehicles."""

import ast
import inspect
from textwrap import dedent
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography.hazmat.primitives.asymmetric import ec

from tesla_fleet_api.const import Method
from tesla_fleet_api.exceptions import ReadOnlyError
from tesla_fleet_api.router import VehicleRouter
from tesla_fleet_api.tesla.fleet import TeslaFleetApi
from tesla_fleet_api.tesla.vehicle.bluetooth import VehicleBluetooth
from tesla_fleet_api.tesla.vehicle.signed import VehicleSigned

VIN = "5YJXCAE43LF123456"
OK = {"response": {"result": True}}


class VehicleReadOnlyTests(IsolatedAsyncioTestCase):
    def create_client(self) -> tuple[TeslaFleetApi, AsyncMock]:
        client = TeslaFleetApi(MagicMock(), "token", server="https://example.invalid")
        request = AsyncMock(return_value=OK)
        client._request = request  # pyright: ignore[reportAttributeAccessIssue]
        client.private_key = ec.generate_private_key(ec.SECP256R1())
        return client, request

    async def test_factories_take_keyword_only_read_only(self) -> None:
        client, _ = self.create_client()

        for name in ("createFleet", "createSigned", "specific", "specificSigned"):
            with self.subTest(name=name):
                factory = getattr(client.vehicles, name)
                with self.assertRaises(TypeError):
                    factory(VIN, True)

                monitor = factory(VIN, read_only=True)
                controller = factory(VIN)
                self.assertTrue(monitor.read_only)
                self.assertFalse(controller.read_only)
                with self.assertRaises(AttributeError):
                    monitor.read_only = False  # pyright: ignore[reportAttributeAccessIssue]

    async def test_fleet_read_only_rejects_writes_before_request(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.createFleet(VIN, read_only=True)

        for name, invoke in (
            ("wake", vehicle.wake_up),
            ("command", vehicle.door_lock),
            ("remove driver", lambda: vehicle.drivers_remove("driver")),
            (
                "create telemetry config",
                lambda: vehicle.fleet_telemetry_config_create(
                    {"vins": [VIN], "config": {}}
                ),
            ),
            ("delete telemetry config", vehicle.fleet_telemetry_config_delete),
            ("create share invite", vehicle.share_invites_create),
            ("signed command", lambda: vehicle.signed_command("payload")),
        ):
            with self.subTest(name=name):
                with self.assertRaises(ReadOnlyError):
                    await invoke()
                request.assert_not_awaited()

    async def test_fleet_read_only_preserves_reads(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.createFleet(VIN, read_only=True)

        self.assertEqual(await vehicle.vehicle_data(), OK)
        request.assert_awaited_with(
            Method.GET, f"api/1/vehicles/{VIN}/vehicle_data", {"endpoints": None}
        )
        await vehicle.vehicle_data_cached()
        request.assert_awaited_with(
            Method.GET, f"api/1/vehicles/{VIN}/vehicle_data_cached"
        )
        await vehicle.fleet_telemetry_config_get()
        request.assert_awaited_with(
            Method.GET, f"api/1/vehicles/{VIN}/fleet_telemetry_config"
        )
        await vehicle.fleet_status([VIN])
        request.assert_awaited_with(
            Method.POST, "api/1/vehicles/fleet_status", json={"vins": [VIN]}
        )

    def test_non_mutating_signed_and_bluetooth_methods(self) -> None:
        # Inspect inherited methods too, even when a send depends on vehicle state.
        expected = {
            "ping",
            "nearby_charging_sites",
            "get_charge_on_solar",
            "get_local_profiles_for_vault_uuid",
            "get_messages",
            "get_rate_tariff",
            "get_managed_charging_sites",
            "fetch_keys_info",
        }
        for vehicle in (VehicleSigned, VehicleBluetooth):
            with self.subTest(vehicle=vehicle.__name__):
                reads = set()
                for name, method in inspect.getmembers(
                    vehicle, inspect.iscoroutinefunction
                ):
                    tree = ast.parse(dedent(inspect.getsource(method)))
                    if any(
                        isinstance(node, ast.keyword)
                        and node.arg == "mutating"
                        and isinstance(node.value, ast.Constant)
                        and node.value.value is False
                        for node in ast.walk(tree)
                    ):
                        reads.add(name)
                self.assertEqual(reads, expected)

    async def test_writable_signed_vehicle_uses_overrides(self) -> None:
        client, parent_request = self.create_client()
        override = AsyncMock()

        class CustomVehicle(VehicleSigned):
            async def signed_command(self, routable_message: str) -> dict[str, Any]:
                await override(routable_message)
                return await super().signed_command(routable_message)

        vehicle = CustomVehicle(client, VIN)
        request = AsyncMock(side_effect=ConnectionError("mock transport"))
        vehicle._request = request
        with self.assertRaises(ConnectionError):
            await vehicle.ping()
        override.assert_awaited_once()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/signed_command",
            json={"routable_message": override.await_args.args[0]},
        )
        parent_request.assert_not_awaited()

    async def test_signed_read_only_rejects_before_handshake_and_signing(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.createSigned(VIN, read_only=True)
        handshake = AsyncMock()
        vehicle._handshake = handshake  # pyright: ignore[reportAttributeAccessIssue]
        sign_command = AsyncMock()
        vehicle._commandHmac = sign_command  # pyright: ignore[reportAttributeAccessIssue]

        for name, invoke in (
            ("vcsec command", vehicle.door_lock),
            ("infotainment command", vehicle.honk_horn),
            ("signed command", lambda: vehicle.signed_command("payload")),
        ):
            with self.subTest(name=name):
                with self.assertRaises(ReadOnlyError):
                    await invoke()
                handshake.assert_not_awaited()
                sign_command.assert_not_awaited()
                request.assert_not_awaited()

        with patch(
            "tesla_fleet_api.tesla.vehicle.signed.sign_fleet_telemetry_config"
        ) as sign_telemetry:
            with self.assertRaises(ReadOnlyError):
                await vehicle.fleet_telemetry_config_create(
                    {"vins": [VIN], "config": {}}
                )
        sign_telemetry.assert_not_called()
        request.assert_not_awaited()

    async def test_signed_read_only_preserves_reads(self) -> None:
        client, request = self.create_client()
        vehicle = client.vehicles.createSigned(VIN, read_only=True)
        self.assertEqual(await vehicle.vehicle_data_cached(), OK)

        # The handshake uses the same POST endpoint as opaque signed writes.
        request.reset_mock()
        request.side_effect = ConnectionError("mock transport")
        with self.assertRaises(ConnectionError):
            await vehicle.ping()
        request.assert_awaited_once()
        self.assertEqual(
            request.await_args.args,
            (Method.POST, f"api/1/vehicles/{VIN}/signed_command"),
        )

    async def test_same_vin_objects_keep_independent_access(self) -> None:
        client, request = self.create_client()
        monitor = client.vehicles.createSigned(VIN, read_only=True)
        controller = client.vehicles.createFleet(VIN)
        await controller.door_lock()
        with self.assertRaises(ReadOnlyError):
            await monitor.door_lock()
        request.assert_awaited_once_with(
            Method.POST, f"api/1/vehicles/{VIN}/command/door_lock"
        )

    def test_router_read_only_requires_every_backend(self) -> None:
        client, _ = self.create_client()
        monitor = client.vehicles.createFleet(VIN, read_only=True)
        other = client.vehicles.createSigned(VIN, read_only=True)
        controller = client.vehicles.createFleet(VIN)
        self.assertTrue(VehicleRouter(monitor, other).read_only)
        self.assertFalse(VehicleRouter(monitor, controller).read_only)
        self.assertFalse(VehicleRouter(controller, monitor).read_only)
        self.assertFalse(VehicleRouter(monitor, other, controller).read_only)
        self.assertFalse(VehicleRouter(monitor, object()).read_only)

    async def test_router_read_only_rejection_is_terminal(self) -> None:
        client, request = self.create_client()

        for name, factory in (
            ("fleet", client.vehicles.createFleet),
            ("signed", client.vehicles.createSigned),
        ):
            with self.subTest(name=name):
                monitor = factory(VIN, read_only=True)
                fallback = MagicMock()
                fallback.door_lock = AsyncMock(return_value=OK)
                router = VehicleRouter(monitor, fallback)

                with self.assertRaises(ReadOnlyError):
                    await router.door_lock()

                fallback.door_lock.assert_not_awaited()
                request.assert_not_awaited()
