"""``VehicleFleet`` parental controls send Tesla's published commands.

Intent: the REST class offers the parental controls Tesla documents at
https://developer.tesla.com/docs/fleet-api/endpoints/vehicle-commands. The
setting names are checked in ``test_cross_transport_parity.py``.
"""

from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class FleetParentalControlsTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        parent = MagicMock()
        self.request = AsyncMock(return_value={"response": {"result": True}})
        parent._request = self.request
        self.vehicle: VehicleFleet[Any] = VehicleFleet(parent, "VIN")

    async def test_activate_and_deactivate_use_separate_commands(self) -> None:
        for activate, command in (
            (True, "parental_controls_activate"),
            (False, "parental_controls_deactivate"),
        ):
            with self.subTest(activate=activate):
                self.request.reset_mock()
                await self.vehicle.parental_controls(activate, "1234")
                self.request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/VIN/command/{command}",
                    json={"pin": "1234"},
                )

    async def test_clear_pin_admin_sends_no_body(self) -> None:
        await self.vehicle.parental_controls_clear_pin_admin()
        self.request.assert_awaited_once_with(
            Method.POST,
            "api/1/vehicles/VIN/command/parental_controls_clear_pin_admin",
        )

    async def test_set_speed_limit(self) -> None:
        await self.vehicle.parental_controls_set_speed_limit(65.0)
        self.request.assert_awaited_once_with(
            Method.POST,
            "api/1/vehicles/VIN/command/parental_controls_set_speed_limit",
            json={"limit_mph": 65.0},
        )
