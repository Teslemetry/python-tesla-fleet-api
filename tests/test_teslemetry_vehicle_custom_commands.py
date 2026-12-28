"""Tests for the ``TeslemetryVehicle`` ``custom_command/*`` methods added for
command parity with Teslemetry's source-verified route inventory.

Each test pins the request shape (method, path, JSON body) this library
sends - not a live response contract. Where Teslemetry's openapi.yaml
documents a route's body, the test follows it.
"""

from __future__ import annotations

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import (
    NavigationOrder,
    DistanceUnit,
    EnergyDisplayFormat,
    Method,
    TemperatureUnit,
    TimeDisplayFormat,
    TirePressureUnit,
)
from tesla_fleet_api.teslemetry.vehicle import TeslemetryVehicle

VIN = "5YJ3E1EA1JF000001"


def _make_vehicle() -> tuple[TeslemetryVehicle, AsyncMock]:
    parent = MagicMock()
    request = AsyncMock(return_value={"response": {"result": True}})
    parent._request = request  # pyright: ignore[reportAttributeAccessIssue]
    return TeslemetryVehicle(parent, VIN), request


class CustomCommandRequestShapeTests(IsolatedAsyncioTestCase):
    """Each ``custom_command/*`` method sends the expected method/path/body."""

    async def test_get_charge_on_solar(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.get_charge_on_solar()
        request.assert_awaited_once_with(
            Method.GET, f"api/1/vehicles/{VIN}/custom_command/charge_on_solar"
        )

    async def test_set_front_zone_lights(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (0, "off"),
            (1, "low"),
            (2, "med"),
            (3, "high"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_front_zone_lights(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/front_zone_light",
                    json={"level": sent},
                )

    async def test_set_rear_zone_lights(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (0, "off"),
            (1, "low"),
            (2, "med"),
            (3, "high"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_rear_zone_lights(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/rear_zone_light",
                    json={"level": sent},
                )

    async def test_set_outlets(self) -> None:
        vehicle, request = _make_vehicle()
        for request_value, outlet_request in (
            (0, "off"),
            (1, "cabin_and_bed"),
            (2, "cabin"),
        ):
            with self.subTest(request=request_value):
                request.reset_mock()
                await vehicle.set_outlets(request_value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_outlets",
                    json={"outlet_request": outlet_request},
                )

    async def test_set_outlet_soc_limit(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_outlet_soc_limit(80)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_outlet_soc_limit",
            json={"percent": 80},
        )

    async def test_set_power_feed(self) -> None:
        vehicle, request = _make_vehicle()
        for request_value, power_feed_request in (
            (0, "off"),
            (1, "feed_1"),
            (2, "feed_2"),
            (3, "feed_1_and_feed_2"),
        ):
            with self.subTest(request=request_value):
                request.reset_mock()
                await vehicle.set_power_feed(request_value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_power_feed",
                    json={"power_feed_request": power_feed_request},
                )

    async def test_set_power_feed_soc_limit(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_power_feed_soc_limit(90)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_power_feed_soc_limit",
            json={"percent": 90},
        )

    async def test_set_lightbar_brightness(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_lightbar_brightness(50)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_lightbar_brightness",
            json={"brightness": 50},
        )

    async def test_set_lightbar_middle(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_lightbar_middle(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_lightbar_middle",
            json={"on": True},
        )

    async def test_set_lightbar_ditch(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_lightbar_ditch(False)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_lightbar_ditch",
            json={"on": False},
        )

    async def test_set_trailer_light_test(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_trailer_light_test(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_trailer_light_test",
            json={"start": True},
        )

    async def test_set_truck_bed_light_auto(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_truck_bed_light_auto(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_truck_bed_light_auto",
            json={"on": True},
        )

    async def test_set_truck_bed_light_brightness(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_truck_bed_light_brightness(75)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_truck_bed_light_brightness",
            json={"brightness": 75},
        )

    async def test_set_powershare_feature(self) -> None:
        vehicle, request = _make_vehicle()
        for on, value in ((True, "on"), (False, "off")):
            with self.subTest(on=on):
                request.reset_mock()
                await vehicle.set_powershare_feature(on)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_powershare_feature",
                    json={"request": value},
                )

    async def test_set_powershare_request(self) -> None:
        vehicle, request = _make_vehicle()
        for on, value in ((True, "on"), (False, "off")):
            with self.subTest(on=on):
                request.reset_mock()
                await vehicle.set_powershare_request(on)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_powershare_request",
                    json={"request": value},
                )

    async def test_set_powershare_discharge_limit(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_powershare_discharge_limit(20)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_powershare_discharge_limit",
            json={"percent": 20},
        )

    async def test_set_recirculation(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_recirculation(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/hvac_recirculation",
            json={"on": True},
        )

    async def test_set_tent_mode(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_tent_mode(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_tent_mode",
            json={"on": True},
        )

    async def test_set_suspension_level(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (1, "entry"),
            (2, "low"),
            (3, "medium"),
            (4, "high"),
            (5, "very_high"),
            (6, "extract"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_suspension_level(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_suspension_level",
                    json={"level": sent},
                )

    async def test_set_low_power_mode(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_low_power_mode(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_low_power_mode",
            json={"on": True},
        )

    async def test_set_keep_accessory_power_mode(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.set_keep_accessory_power_mode(True)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_keep_accessory_power_mode",
            json={"on": True},
        )

    async def test_manual_preconditioning_start(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.manual_preconditioning_start()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/start_manual_preconditioning",
        )

    async def test_manual_preconditioning_stop(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.manual_preconditioning_stop()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/stop_manual_preconditioning",
        )

    async def test_set_temperature_unit(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (TemperatureUnit.FAHRENHEIT, "fahrenheit"),
            (TemperatureUnit.CELSIUS, "celsius"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_temperature_unit(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_temperature_unit",
                    json={"unit": sent},
                )

    async def test_set_distance_unit(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (DistanceUnit.MILES, "miles"),
            (DistanceUnit.KILOMETERS, "kilometers"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_distance_unit(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_distance_unit",
                    json={"unit": sent},
                )

    async def test_set_time_display_format(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (TimeDisplayFormat.HOUR_12, "12"),
            (TimeDisplayFormat.HOUR_24, "24"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_time_display_format(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_time_display_format",
                    json={"format": sent},
                )

    async def test_set_tire_pressure_unit(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (TirePressureUnit.PSI, "psi"),
            (TirePressureUnit.BAR, "bar"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_tire_pressure_unit(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_tire_pressure_unit",
                    json={"unit": sent},
                )

    async def test_set_energy_display_format(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (EnergyDisplayFormat.PERCENTAGE, "percentage"),
            (EnergyDisplayFormat.DISTANCE, "distance"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.set_energy_display_format(value)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/set_energy_display_format",
                    json={"format": sent},
                )

    async def test_parental_controls(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.parental_controls(True, "1234")
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/parental_controls",
            json={"activate": True, "pin": "1234"},
        )

    async def test_parental_controls_clear_pin(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.parental_controls_clear_pin("1234")
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/parental_controls_clear_pin",
            json={"pin": "1234"},
        )

    async def test_parental_controls_clear_pin_admin(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.parental_controls_clear_pin_admin()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/parental_controls_clear_pin_admin",
        )

    async def test_parental_controls_enable_setting(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (0, "speed_limit"),
            (1, "acceleration"),
            (2, "safety_features"),
            (3, "curfew"),
            (4, "browser_blocked"),
            (5, "theater_blocked"),
            (6, "arcade_blocked"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.parental_controls_enable_setting(value, True)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/parental_controls_enable_setting",
                    json={"setting": sent, "enable": True},
                )

    async def test_parental_controls_set_speed_limit(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.parental_controls_set_speed_limit(65.0)
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/parental_controls_set_speed_limit",
            json={"limit_mph": 65.0},
        )

    async def test_navigation_gps_destination_request(self) -> None:
        vehicle, request = _make_vehicle()
        for value, sent in (
            (NavigationOrder.REPLACE, "replace"),
            (NavigationOrder.PREPEND, "prepend"),
            (NavigationOrder.APPEND, "append"),
        ):
            with self.subTest(value=value):
                request.reset_mock()
                await vehicle.navigation_gps_destination_request(
                    37.3230, -122.0322, "Tesla HQ", value
                )
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{VIN}/custom_command/navigation_gps_destination",
                    json={
                        "lat": 37.3230,
                        "lon": -122.0322,
                        "destination": "Tesla HQ",
                        "order": sent,
                    },
                )

    async def test_auto_secure_vehicle(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.auto_secure_vehicle()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/auto_secure_vehicle",
        )

    async def test_cancel_soh_test(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.cancel_soh_test()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/cancel_soh_test",
        )

    async def test_get_nearby_charging_sites_omits_unset_fields(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.get_nearby_charging_sites()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/get_nearby_charging_sites",
            json={},
        )

    async def test_get_nearby_charging_sites_with_params(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.get_nearby_charging_sites(
            count=5, radius=25, include_metadata=True
        )
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/get_nearby_charging_sites",
            json={"count": 5, "radius": 25, "include_metadata": True},
        )

    async def test_get_rate_tariff(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.get_rate_tariff()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/get_rate_tariff",
        )

    async def test_trigger_rate_tariff_update(self) -> None:
        vehicle, request = _make_vehicle()
        await vehicle.trigger_rate_tariff_update()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/set_rate_tariff",
        )


class TonneauTests(IsolatedAsyncioTestCase):
    """Tonneau methods mirror the signed ``Commands`` names via ``closure``."""

    async def _assert_tonneau(self, method: str, body: str) -> None:
        vehicle, request = _make_vehicle()
        result = await getattr(vehicle, method)()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/closure",
            json={"tonneau": body},
        )
        self.assertEqual(result, {"response": {"result": True}})

    async def test_open_tonneau(self) -> None:
        await self._assert_tonneau("open_tonneau", "open")

    async def test_close_tonneau(self) -> None:
        await self._assert_tonneau("close_tonneau", "close")

    async def test_stop_tonneau(self) -> None:
        await self._assert_tonneau("stop_tonneau", "stop")

    async def test_router_prefers_ble_and_falls_back_to_cloud(self) -> None:
        from tesla_fleet_api.router import VehicleRouter

        class _Ble:
            vin = VIN

            def __init__(self, fail: bool) -> None:
                self.fail = fail
                self.calls = 0

            async def open_tonneau(self) -> dict[str, bool]:
                self.calls += 1
                if self.fail:
                    raise ConnectionError("ble down")
                return {"ble": True}

        cloud, request = _make_vehicle()

        ble = _Ble(fail=False)
        self.assertEqual(await VehicleRouter(ble, cloud).open_tonneau(), {"ble": True})
        request.assert_not_awaited()

        ble = _Ble(fail=True)
        await VehicleRouter(ble, cloud).open_tonneau()
        self.assertEqual(ble.calls, 1)
        request.assert_awaited_once()


class RearTrunkTests(IsolatedAsyncioTestCase):
    """Rear trunk methods mirror the ``VehicleBluetooth`` names via ``closure``."""

    async def _assert_rear_trunk(self, method: str, body: str) -> None:
        vehicle, request = _make_vehicle()
        result = await getattr(vehicle, method)()
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/closure",
            json={"rearTrunk": body},
        )
        self.assertEqual(result, {"response": {"result": True}})

    async def test_open_rear_trunk(self) -> None:
        await self._assert_rear_trunk("open_rear_trunk", "open")

    async def test_close_rear_trunk(self) -> None:
        await self._assert_rear_trunk("close_rear_trunk", "close")

    async def test_router_prefers_ble_and_falls_back_to_cloud(self) -> None:
        from tesla_fleet_api.router import VehicleRouter

        class _Ble:
            vin = VIN

            def __init__(self, fail: bool) -> None:
                self.fail = fail
                self.calls = 0

            async def close_rear_trunk(self) -> dict[str, bool]:
                self.calls += 1
                if self.fail:
                    raise ConnectionError("ble down")
                return {"ble": True}

        cloud, request = _make_vehicle()

        ble = _Ble(fail=False)
        self.assertEqual(
            await VehicleRouter(ble, cloud).close_rear_trunk(), {"ble": True}
        )
        request.assert_not_awaited()

        ble = _Ble(fail=True)
        result = await VehicleRouter(ble, cloud).close_rear_trunk()
        self.assertEqual(ble.calls, 1)
        self.assertEqual(result, {"response": {"result": True}})
        request.assert_awaited_once_with(
            Method.POST,
            f"api/1/vehicles/{VIN}/custom_command/closure",
            json={"rearTrunk": "close"},
        )
