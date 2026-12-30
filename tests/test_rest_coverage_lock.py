"""Coverage lock for Tesla's REST names, beside ``test_proto_coverage_lock.py``.

Intent: every command and energy endpoint Tesla publishes is either in
``VehicleFleet``/``EnergySite`` or listed here with why not, and every path of
theirs that Tesla does not document is listed with why it is there.

When this fails, add the method or give the name a reason. The stored names are
refreshed by hand from what ``tesla_rest_names.py`` reports.
"""

import inspect
import json
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase

from cryptography.hazmat.primitives.asymmetric import rsa
from tesla_rest_names import STORED

from tesla_fleet_api.const import Method, NavigationOrder
from tesla_fleet_api.exceptions import TeslaFleetError
from tesla_fleet_api.tesla.energysite import EnergySite
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet
from tesla_fleet_api.teslemetry.vehicle import TeslemetryVehicle
from tesla_fleet_api.tessie.vehicle import TessieVehicle

# VehicleFleet reads the model from the VIN.
_VIN = "5YJ30000000000000"

_PROXY_ONLY = (
    "Only the proxy names it, not Tesla's command page. "
    "The signed and Teslemetry classes have it."
)
_MANAGED = "Tesla's proxy refuses to sign it and Tesla's command page omits it."

VEHICLE_NOT_IN_LIBRARY = {
    "close_tonneau": _PROXY_ONLY,
    "open_tonneau": _PROXY_ONLY,
    "stop_tonneau": _PROXY_ONLY,
    "keep_accessory_power_mode": _PROXY_ONLY,
    "set_low_power_mode": _PROXY_ONLY,
    "set_managed_charge_current_request": _MANAGED,
    "set_managed_charger_location": _MANAGED,
    "set_managed_scheduled_charging_time": _MANAGED,
}

ENERGY_NOT_IN_LIBRARY = {
    "api/1/products": "Not a site endpoint: TeslaFleetApi.products() has it.",
}

VEHICLE_UNDOCUMENTED = {
    "take_drivenote": "Long-standing method; on neither Tesla's page nor its proxy.",
    "batch_remove_charge_schedules": "On neither Tesla's page nor its proxy.",
    "batch_remove_precondition_schedules": "On neither Tesla's page nor its proxy.",
}

ENERGY_UNDOCUMENTED = {
    "command": "Carries unsigned energy device commands.",
    "device_command": "Carries signed energy device commands.",
}

# Arguments for the methods that refuse to send a request without them.
_ARGUMENTS: dict[str, dict[str, Any]] = {
    "add_authorized_client": {"public_key": b"key"},
    "add_charge_schedule": {"start_time": 1},
    "navigation_gps_destination_request": {"order": NavigationOrder.REPLACE},
    "set_drive_tag": {"drives": [1], "tag": "work"},
    "set_speed_limit": {"limit_mph": 55},
    "tessie_add_charge_schedule": {"start_time": 1, "end_time": 2},
    "remove_authorized_client": {"public_key": b"key"},
    "set_config_json": {"min_site_meter_power_ac": -1},
    "set_on_grid_solar_curtailment": {"enabled": True},
    "set_wall_connector_charge_schedule": {"start_seconds": 1, "end_seconds": 2},
}

# Methods whose path depends on an argument, with the value for the other path.
_OTHER_PATH: dict[str, dict[str, Any]] = {"parental_controls": {"activate": False}}


class _RecordingParent:
    wait_for_completion = True
    max_attempts = 1

    async def _request_bytes(self, path: str, **kwargs: Any) -> bytes:
        await self._request(Method.GET, path, **kwargs)
        return b""

    def __init__(self) -> None:
        self.non_get: set[tuple[str, str]] = set()
        self.requests: list[tuple[str, dict[str, Any]]] = []

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
    ) -> dict[str, Any]:
        if method != Method.GET:
            self.non_get.add((method, path))
        self.requests.append((path, params or {}))
        return {}


async def _call_every_method(target: object) -> None:
    for name, method in inspect.getmembers(target, inspect.iscoroutinefunction):
        if name.startswith("_"):
            continue
        arguments: dict[str, Any] = {
            parameter.name: 1
            for parameter in inspect.signature(method).parameters.values()
            if parameter.default is parameter.empty
        }
        arguments.update(_ARGUMENTS.get(name, {}))
        calls = [arguments]
        if name in _OTHER_PATH:
            calls.append(arguments | _OTHER_PATH[name])
        for call in calls:
            try:
                await method(**call)
            except TeslaFleetError:
                # A signed-only method without a key, or the empty reply.
                pass


class RestCoverageLockTests(IsolatedAsyncioTestCase):
    async def test_read_only_vehicle_requests(self) -> None:
        fleet_status = (Method.POST, "api/1/vehicles/fleet_status")
        prefix = f"api/1/vehicles/{_VIN}/custom_command/"
        for vehicle in (VehicleFleet, TeslemetryVehicle, TessieVehicle):
            with self.subTest(vehicle=vehicle.__name__):
                parent = _RecordingParent()
                await _call_every_method(
                    vehicle(cast(Any, parent), _VIN, read_only=True)
                )
                expected = {fleet_status}
                if vehicle is TeslemetryVehicle:
                    expected.update(
                        {
                            (Method.POST, prefix + "ping"),
                            (Method.POST, prefix + "get_nearby_charging_sites"),
                            (Method.POST, prefix + "get_rate_tariff"),
                        }
                    )
                self.assertEqual(parent.non_get, expected)

    async def test_vehicle_commands(self) -> None:
        parent = _RecordingParent()
        await _call_every_method(VehicleFleet(cast(Any, parent), _VIN))
        paths = {path for path, _ in parent.requests}
        commands = {
            path.removeprefix(f"api/1/vehicles/{_VIN}/command/")
            for path in paths
            if path.startswith(f"api/1/vehicles/{_VIN}/command/")
        }
        stored = json.loads(STORED.read_text())
        published = set(stored["docs_vehicle"]) | set(stored["proxy"])
        # The proxy lists wake_up, which Tesla serves outside command/.
        served = commands | (
            {"wake_up"} if f"api/1/vehicles/{_VIN}/wake_up" in paths else set[str]()
        )

        self.assertEqual(published - served, set(VEHICLE_NOT_IN_LIBRARY))
        self.assertEqual(
            commands - set(stored["docs_vehicle"]), set(VEHICLE_UNDOCUMENTED)
        )

    async def test_energy_endpoints(self) -> None:
        parent = _RecordingParent()
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        # Unsigned and signed sites send device commands to different paths.
        await _call_every_method(EnergySite(cast(Any, parent), 1))
        await _call_every_method(
            EnergySite(cast(Any, parent), 1, private_key=key, din="DIN")
        )
        served = {
            path.removeprefix("api/1/energy_sites/1/")
            + (f"?kind={params['kind']}" if "kind" in params else "")
            for path, params in parent.requests
        }
        documented = set(json.loads(STORED.read_text())["docs_energy"])

        self.assertEqual(documented - served, set(ENERGY_NOT_IN_LIBRARY))
        self.assertEqual(served - documented, set(ENERGY_UNDOCUMENTED))
