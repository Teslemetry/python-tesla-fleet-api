"""Fleet REST media commands."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class FleetMediaCommandTests(IsolatedAsyncioTestCase):
    async def test_media_volume_up(self) -> None:
        parent = MagicMock()
        parent._request = AsyncMock(return_value={"response": {"result": True}})
        vehicle = VehicleFleet(parent, "VIN")

        response = await vehicle.media_volume_up()

        self.assertEqual(response, {"response": {"result": True}})
        parent._request.assert_awaited_once_with(
            Method.POST, "api/1/vehicles/VIN/command/media_volume_up"
        )
