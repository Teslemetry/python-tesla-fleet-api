"""Unit tests for the Fleet API service history and cached vehicle data endpoints."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class ServiceHistoryAndCachedDataTests(IsolatedAsyncioTestCase):
    """Each read must send the request Tesla documents.

    Source: https://developer.tesla.com/docs/fleet-api/endpoints/vehicle-endpoints#service-history
    """

    def setUp(self) -> None:
        self.request = AsyncMock(return_value={"response": {}})
        parent = MagicMock()
        parent._request = self.request  # pyright: ignore[reportAttributeAccessIssue]
        self.vehicle = VehicleFleet(parent, "5YJXCAE43LF123456")

    async def test_service_history_sends_the_page_and_page_size(self) -> None:
        await self.vehicle.service_history(page=2, per_page=50)

        self.request.assert_awaited_once_with(
            Method.GET,
            "api/1/vehicles/5YJXCAE43LF123456/service_history",
            {"page": 2, "per_page": 50},
        )

    async def test_service_visit_puts_the_visit_id_in_the_path(self) -> None:
        await self.vehicle.service_visit(12345678)

        self.request.assert_awaited_once_with(
            Method.GET,
            "api/1/vehicles/5YJXCAE43LF123456/service_history/12345678",
        )

    async def test_vehicle_data_cached_sends_no_parameters(self) -> None:
        await self.vehicle.vehicle_data_cached()

        self.request.assert_awaited_once_with(
            Method.GET,
            "api/1/vehicles/5YJXCAE43LF123456/vehicle_data_cached",
        )
