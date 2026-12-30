"""Energy site reads: the request each one sends.

Source, unless a class names its own:
https://developer.tesla.com/docs/fleet-api/endpoints/energy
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


class UndocumentedHistoryTests(IsolatedAsyncioTestCase):
    """Each method asks calendar_history for its own kind, with energy_history's arguments.

    Source: the request to read the four kinds Tesla answers but does not
    document. Kinds as Tesla's North America server accepted them on 2026-12-31.
    """

    async def test_sends_kind_and_arguments(self) -> None:
        for method, kind in (
            ("self_consumption_history", "self_consumption"),
            ("power_history", "power"),
            ("soe_history", "soe"),
            ("savings_history", "savings"),
        ):
            with self.subTest(method=method):
                parent = MagicMock()
                parent._request = AsyncMock(return_value={"response": {}})
                site = EnergySite(parent, 12345)

                await getattr(site, method)(
                    "day",
                    "2026-12-29T00:00:00+10:00",
                    "2026-12-29T23:59:59+10:00",
                    "Australia/Brisbane",
                )

                parent._request.assert_awaited_once_with(
                    Method.GET,
                    "api/1/energy_sites/12345/calendar_history",
                    params={
                        "kind": kind,
                        "start_date": "2026-12-29T00:00:00+10:00",
                        "end_date": "2026-12-29T23:59:59+10:00",
                        "period": "day",
                        "time_zone": "Australia/Brisbane",
                    },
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
