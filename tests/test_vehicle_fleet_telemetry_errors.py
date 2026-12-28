"""Unit test for the per-vehicle Fleet API streaming errors endpoint."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class FleetTelemetryErrorsTests(IsolatedAsyncioTestCase):
    """fleet_telemetry_errors must read one vehicle, the way Tesla documents it.

    Source: https://developer.tesla.com/docs/fleet-api/endpoints/vehicle-endpoints#fleet-telemetry-errors
    """

    async def test_reads_the_vehicle_path_without_parameters(self) -> None:
        parent = MagicMock()
        request = AsyncMock(return_value={"response": {"fleet_telemetry_errors": []}})
        parent._request = request  # pyright: ignore[reportAttributeAccessIssue]
        vehicle = VehicleFleet(parent, "5YJXCAE43LF123456")

        await vehicle.fleet_telemetry_errors()

        request.assert_awaited_once_with(
            Method.GET,
            "api/1/vehicles/5YJXCAE43LF123456/fleet_telemetry_errors",
        )
