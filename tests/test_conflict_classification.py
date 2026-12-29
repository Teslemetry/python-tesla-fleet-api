"""A 409 reaches callers as a ``TeslaFleetError`` naming the cause.

Source: https://github.com/Teslemetry/hass-teslemetry/issues/445, where a
command refused because Teslemetry's key was not paired surfaced as a raw
``aiohttp.ClientResponseError`` and was reported as a lost connection.
"""

from typing import Any
from unittest import IsolatedAsyncioTestCase

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from tesla_fleet_api.exceptions import Conflict, EnergySiteNotPaired
from tesla_fleet_api.teslemetry import Teslemetry

SITE_ID = 12345
VIN = "5YJXCAE43LF123456"

# Bodies as the Teslemetry API sends them.
SITE_NOT_PAIRED = {
    "response": None,
    "error": "energy_site_not_paired",
    "error_description": (
        "Teslemetry's key is not verified on this energy gateway: add it with "
        "add_authorized_client, toggle the Powerwall power switch, then check "
        "authorized_clients"
    ),
}
VEHICLE_NOT_PAIRED = {
    "response": None,
    "error": "vehicle_not_paired",
    "error_description": (
        "Teslemetry's virtual key isn't paired with this vehicle, and Tesla "
        "refuses this command without it. Pair the key at "
        "https://tesla.com/_ak/teslemetry.com, then retry."
    ),
}


class ConflictClassificationTests(IsolatedAsyncioTestCase):
    async def _api(self, body: dict[str, Any] | None) -> Teslemetry:
        async def refuse(_: web.Request) -> web.Response:
            if body is None:
                return web.Response(status=409, text="Conflict")
            return web.json_response(body, status=409)

        app = web.Application()
        app.router.add_route("*", "/{path:.*}", refuse)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        session = aiohttp.ClientSession()
        self.addAsyncCleanup(session.close)
        return Teslemetry(
            session, access_token="token", server=str(server.make_url("")).rstrip("/")
        )

    async def test_unpaired_site_refuses_battery_commands_by_name(self) -> None:
        site = (await self._api(SITE_NOT_PAIRED)).energySites.create(SITE_ID)
        for name, command in (
            ("dispatch", lambda: site.dispatch_battery_power(5000, 600)),
            ("resume", site.resume_battery_operation),
        ):
            with self.subTest(command=name):
                with self.assertRaises(EnergySiteNotPaired) as ctx:
                    await command()
                self.assertEqual(ctx.exception.data, SITE_NOT_PAIRED)

    async def test_other_conflict_keeps_the_api_explanation(self) -> None:
        vehicle = (await self._api(VEHICLE_NOT_PAIRED)).vehicles.create(VIN)
        with self.assertRaises(Conflict) as ctx:
            await vehicle.door_lock()
        self.assertIs(type(ctx.exception), Conflict)
        self.assertEqual(ctx.exception.data, VEHICLE_NOT_PAIRED)

    async def test_conflict_without_json_keeps_its_text(self) -> None:
        site = (await self._api(None)).energySites.create(SITE_ID)
        with self.assertRaises(Conflict) as ctx:
            await site.resume_battery_operation()
        self.assertIs(type(ctx.exception), Conflict)
        self.assertEqual(ctx.exception.data, "Conflict")
