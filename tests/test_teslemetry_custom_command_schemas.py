"""Every ``TeslemetryVehicle`` ``custom_command`` body matches Teslemetry's schema.

Six of these bodies shipped with keys guessed before Teslemetry published its
openapi.yaml, and ten sent the protobuf int where the route takes an enum
string. The routes validate bodies strictly, with no type coercion, so each of
those commands got a 400 for every caller. This test checks each body the
library sends against the route's request schema, pinned in
``tests/fixtures/teslemetry_custom_command_schemas.json`` (regenerate it with
``teslemetry_custom_command_schemas_gen.py`` beside it).

It checks key names (a key the schema does not list, or a required key the
body leaves out), each value's JSON type and, where the schema lists them, that
the value is one of its enum members. Bounds such as ``minimum`` are not
checked.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any, Callable
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import (
    NavigationOrder,
    ClosureState,
    DistanceUnit,
    EnergyDisplayFormat,
    SeatHeaterLevel,
    TemperatureUnit,
    TimeDisplayFormat,
    TirePressureUnit,
)
from tesla_fleet_api.teslemetry.vehicle import TeslemetryVehicle

VIN = "5YJ3E1EA1JF000001"
ROUTE_PREFIX = f"api/1/vehicles/{VIN}/custom_command/"

ROUTES: dict[str, Any] = json.loads(
    (
        Path(__file__).parent / "fixtures" / "teslemetry_custom_command_schemas.json"
    ).read_text()
)["routes"]

Call = tuple[tuple[Any, ...], dict[str, Any]]

# Each method's calls: one setting every optional argument, so the body holds
# every key it can, and one leaving them unset, so it holds only what it must.
CALLS: dict[str, list[Call]] = {
    "ping": [((), {})],
    "closure": [
        (
            (),
            {
                "front_driver_door": ClosureState.OPEN,
                "front_passenger_door": ClosureState.OPEN,
                "rear_driver_door": ClosureState.OPEN,
                "rear_passenger_door": ClosureState.OPEN,
                "rear_trunk": ClosureState.OPEN,
                "front_trunk": ClosureState.OPEN,
                "charge_port": ClosureState.OPEN,
                "tonneau": ClosureState.OPEN,
            },
        ),
        ((), {}),
    ],
    "seat_heater": [
        (
            (),
            {
                "front_left": SeatHeaterLevel.LOW,
                "front_right": SeatHeaterLevel.LOW,
                "rear_left": SeatHeaterLevel.LOW,
                "rear_right": SeatHeaterLevel.LOW,
                "rear_left_back": SeatHeaterLevel.LOW,
                "rear_center": SeatHeaterLevel.LOW,
                "rear_right_back": SeatHeaterLevel.LOW,
                "third_row_left": SeatHeaterLevel.LOW,
                "third_row_right": SeatHeaterLevel.LOW,
            },
        ),
        ((), {}),
    ],
    "charge_on_solar": [
        ((), {"enabled": True, "lower_charge_limit": 20, "upper_charge_limit": 80}),
        ((), {}),
    ],
    "get_charge_on_solar": [((), {})],
    "dashcam_save": [((), {})],
    "play_video": [(("https://www.youtube.com/watch?v=BO1XXRwp3mc",), {})],
    "stop_light_show": [((), {})],
    "start_light_show": [
        ((1,), {"start_time": 1766102400000, "volume": 0.5, "dance_moves": True}),
        ((1,), {}),
    ],
    "clear_pin_to_drive": [(("1234",), {})],
    "remove_key": [((), {})],
    "set_front_zone_lights": [((2,), {})],
    "set_rear_zone_lights": [((1,), {})],
    "set_outlets": [((1,), {})],
    "set_outlet_soc_limit": [((50,), {})],
    "set_power_feed": [((3,), {})],
    "set_power_feed_soc_limit": [((50,), {})],
    "set_lightbar_brightness": [((50,), {})],
    "set_lightbar_middle": [((True,), {})],
    "set_lightbar_ditch": [((True,), {})],
    "set_trailer_light_test": [((True,), {})],
    "set_truck_bed_light_auto": [((True,), {})],
    "set_truck_bed_light_brightness": [((50,), {})],
    "set_powershare_feature": [((True,), {})],
    "set_powershare_request": [((True,), {})],
    "set_powershare_discharge_limit": [((50,), {})],
    "set_recirculation": [((True,), {})],
    "set_tent_mode": [((True,), {})],
    "set_suspension_level": [((2,), {})],
    "set_low_power_mode": [((True,), {})],
    "set_keep_accessory_power_mode": [((True,), {})],
    "manual_preconditioning_start": [((), {})],
    "manual_preconditioning_stop": [((), {})],
    "set_temperature_unit": [((TemperatureUnit.CELSIUS,), {})],
    "set_distance_unit": [((DistanceUnit.KILOMETERS,), {})],
    "set_time_display_format": [((TimeDisplayFormat.HOUR_24,), {})],
    "set_tire_pressure_unit": [((TirePressureUnit.PSI,), {})],
    "set_energy_display_format": [((EnergyDisplayFormat.PERCENTAGE,), {})],
    "parental_controls": [((True, "1234"), {})],
    "parental_controls_clear_pin": [(("1234",), {})],
    "parental_controls_clear_pin_admin": [((), {})],
    "parental_controls_enable_setting": [((setting, True), {}) for setting in range(7)],
    "parental_controls_set_speed_limit": [((65.0,), {})],
    "navigation_gps_destination_request": [
        ((-27.4698, 153.0251, "Brisbane", NavigationOrder.REPLACE), {}),
    ],
    "auto_secure_vehicle": [((), {})],
    "cancel_soh_test": [((), {})],
    "get_nearby_charging_sites": [
        ((), {"count": 5, "radius": 25, "include_metadata": True}),
        ((), {}),
    ],
    "get_rate_tariff": [((), {})],
    "trigger_rate_tariff_update": [((), {})],
}


# A bool is an int in Python but never a JSON number.
_JSON_TYPES: dict[str, Callable[[Any], bool]] = {
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
}


def _custom_command_methods() -> set[str]:
    """Methods defined on ``TeslemetryVehicle`` that call a custom_command route."""
    return {
        name
        for name, member in vars(TeslemetryVehicle).items()
        if inspect.iscoroutinefunction(member)
        and "custom_command/" in inspect.getsource(member)
    }


class CustomCommandSchemaTests(IsolatedAsyncioTestCase):
    def test_every_custom_command_method_is_checked(self) -> None:
        """A new custom_command method needs an entry in ``CALLS``."""
        self.assertEqual(_custom_command_methods() - set(CALLS), set())
        self.assertEqual(set(CALLS) - _custom_command_methods(), set())

    async def test_bodies_match_openapi_schema(self) -> None:
        for name, calls in CALLS.items():
            for args, kwargs in calls:
                with self.subTest(method=name, args=args, kwargs=kwargs):
                    parent = MagicMock()
                    request = AsyncMock(return_value={"response": {"result": True}})
                    parent._request = request  # pyright: ignore[reportAttributeAccessIssue]
                    await getattr(TeslemetryVehicle(parent, VIN), name)(*args, **kwargs)

                    request.assert_awaited_once()
                    method, path = request.await_args.args
                    self.assertTrue(path.startswith(ROUTE_PREFIX), path)
                    route = f"{method} {path.removeprefix(ROUTE_PREFIX)}"
                    self.assertIn(route, ROUTES, "route is not in openapi.yaml")
                    spec = ROUTES[route]
                    body: dict[str, Any] | None = request.await_args.kwargs.get("json")

                    if spec["schema"] is None:
                        self.assertIsNone(body, f"{route} takes no body")
                        continue
                    if body is None:
                        self.assertFalse(spec["body_required"], f"{route} needs a body")
                        continue
                    allowed = set(spec["schema"].get("properties", {}))
                    required = set(spec["schema"].get("required", []))
                    self.assertEqual(
                        set(body) - allowed, set(), f"keys {route} does not take"
                    )
                    self.assertEqual(
                        required - set(body), set(), f"keys {route} requires"
                    )
                    for key, value in body.items():
                        prop = spec["schema"]["properties"][key]
                        self.assertTrue(
                            _JSON_TYPES[prop["type"]](value),
                            f"{route} {key}={value!r} is not a JSON {prop['type']}",
                        )
                        if "enum" in prop:
                            self.assertIn(
                                value, prop["enum"], f"{route} {key} enum member"
                            )
