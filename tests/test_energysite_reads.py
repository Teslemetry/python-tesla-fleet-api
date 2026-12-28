"""Energy site reads that take no arguments.

Intent: each method reads the path Tesla documents for it.
Source: https://developer.tesla.com/docs/fleet-api/endpoints/energy
"""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.energysite import EnergySite


class EnergySiteReadTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        parent = MagicMock()
        self.request = AsyncMock(return_value={"response": {}})
        parent._request = self.request
        self.site = EnergySite(parent, 12345)

    async def test_backup_time_remaining(self) -> None:
        await self.site.backup_time_remaining()

        self.request.assert_awaited_once_with(
            Method.GET, "api/1/energy_sites/12345/backup_time_remaining"
        )

    async def test_charger_live_status(self) -> None:
        await self.site.charger_live_status()

        self.request.assert_awaited_once_with(
            Method.GET, "api/1/energy_sites/12345/charger_live_status"
        )

    async def test_site_status(self) -> None:
        await self.site.site_status()

        self.request.assert_awaited_once_with(
            Method.GET, "api/1/energy_sites/12345/site_status"
        )

    async def test_tariff_rate(self) -> None:
        await self.site.tariff_rate()

        self.request.assert_awaited_once_with(
            Method.GET, "api/1/energy_sites/12345/tariff_rate"
        )
