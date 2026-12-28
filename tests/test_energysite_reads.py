"""Energy site reads that take no arguments.

Intent: each method reads the path Tesla documents for it.
Source: https://developer.tesla.com/docs/fleet-api/endpoints/energy
"""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from tesla_fleet_api.const import Method
from tesla_fleet_api.exceptions import ResponseError
from tesla_fleet_api.tesla.energysite import EnergySite
from tesla_fleet_api.tesla.fleet import TeslaFleetApi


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


class TariffRateBodyTests(IsolatedAsyncioTestCase):
    """Tesla documents an empty 200 from tariff_rate for Tesla Electric sites."""

    async def _tariff_rate(self, body: str, content_type: str | None) -> object:
        async def handler(_: web.Request) -> web.Response:
            return web.Response(text=body, content_type=content_type)

        app = web.Application()
        app.router.add_get("/api/1/energy_sites/12345/tariff_rate", handler)
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            api = TeslaFleetApi(
                session=session, access_token="token", server=str(server.make_url(""))
            )
            return await EnergySite(api, 12345).tariff_rate()

    async def test_empty_200_is_none(self) -> None:
        for content_type in (None, "application/json"):
            with self.subTest(content_type=content_type):
                self.assertIsNone(await self._tariff_rate("", content_type))

    async def test_non_json_page_still_raises(self) -> None:
        with self.assertRaises(ResponseError):
            await self._tariff_rate("<html>Maintenance</html>", "text/html")
