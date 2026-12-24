"""The debug log hides PINs, passwords and tokens and still shows the rest.

Intent: a security review found valet PINs, speed limit PINs and sign-in tokens
readable in debug logs. Requests go to a local HTTP server, so the logged URLs
and errors are aiohttp's own, and the tests can check what was really sent.
"""

from __future__ import annotations

import base64
import json
from typing import Any
from unittest import IsolatedAsyncioTestCase

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from tesla_fleet_api.router import Router
from tesla_fleet_api.tesla.fleet import TeslaFleetApi
from tesla_fleet_api.teslemetry.teslemetry import Teslemetry
from tesla_fleet_api.tessie.tessie import Tessie

LOGGER_NAME = "tesla_fleet_api"
VIN = "5YJ3E1EA7PF612648"
OK = {"response": {"result": True, "reason": ""}}


class LogRedactionTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.reply: Any = OK
        self.reply_text: str | None = None
        self.status = 200
        self.sent_body: Any = None
        self.sent_query: dict[str, str] = {}

        async def handler(request: web.Request) -> web.Response:
            body = await request.text()
            self.sent_body = json.loads(body) if body else None
            self.sent_query = dict(request.query)
            return web.Response(
                text=self.reply_text or json.dumps(self.reply),
                status=self.status,
                content_type="application/json",
            )

        app = web.Application()
        app.router.add_route("*", "/{path:.*}", handler)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.server = f"http://{server.host}:{server.port}"

    def _session(self, **kwargs: Any) -> aiohttp.ClientSession:
        session = aiohttp.ClientSession(**kwargs)
        self.addAsyncCleanup(session.close)
        return session

    def _fleet(self) -> TeslaFleetApi:
        return TeslaFleetApi(
            session=self._session(), access_token="bearer", server=self.server
        )

    def _tessie(self, **kwargs: Any) -> Tessie:
        api = Tessie(session=self._session(**kwargs), access_token="bearer")
        api.server = self.server
        return api

    async def test_valet_password_in_body(self) -> None:
        vehicle = self._fleet().vehicles.createFleet(VIN)

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            await vehicle.set_valet_mode(True, "7391")

        log = "\n".join(captured.output)
        self.assertEqual(self.sent_body, {"on": True, "password": "7391"})
        self.assertNotIn("7391", log)
        self.assertIn('Body: {"on": true, "password": "[redacted]"}', log)
        self.assertIn(f"/api/1/vehicles/{VIN}/command/set_valet_mode", log)
        self.assertIn("command=set_valet_mode transport=fleet result=True", log)

    async def test_speed_limit_pin_in_body(self) -> None:
        vehicle = self._fleet().vehicles.createFleet(VIN)

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            await vehicle.speed_limit_clear_pin("7391")

        log = "\n".join(captured.output)
        self.assertEqual(self.sent_body, {"pin": "7391"})
        self.assertNotIn("7391", log)
        self.assertIn("command=speed_limit_clear_pin transport=fleet result=True", log)

    async def test_tessie_pin_in_query(self) -> None:
        vehicle = self._tessie().vehicles.create(VIN)

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            await vehicle.enable_valet("7391", max_attempts=2)

        log = "\n".join(captured.output)
        self.assertEqual(
            self.sent_query,
            {"wait_for_completion": "true", "max_attempts": "2", "pin": "7391"},
        )
        self.assertNotIn("7391", log)
        self.assertIn("'pin': '[redacted]'", log)
        self.assertIn("pin=[redacted]", log)
        self.assertIn("'max_attempts': 2", log)
        self.assertIn("max_attempts=2", log)
        self.assertIn("command=enable_valet transport=tessie result=True", log)

    async def test_pin_in_error_url_through_router(self) -> None:
        """A session that raises by itself puts the whole URL in the error,
        which both the request and the router log."""
        self.status = 404
        vehicle = self._tessie(raise_for_status=True).vehicles.create(VIN)
        router = Router(vehicle, vehicle)

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            with self.assertRaises(aiohttp.ClientResponseError) as raised:
                await router.enable_valet("7391")

        log = "\n".join(captured.output)
        self.assertIn("pin=7391", str(raised.exception))
        self.assertNotIn("7391", log)
        for source in ("transport=tessie", "backend="):
            self.assertTrue(
                any(
                    f"command=enable_valet {source}" in line
                    and "error=ClientResponseError: 404, message='Not Found'" in line
                    for line in captured.output
                ),
                log,
            )

    async def test_migrate_to_oauth_tokens(self) -> None:
        self.reply = {
            "access_token": "new-access-7391",
            "refresh_token": "new-refresh-7391",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
        api = Teslemetry(session=self._session(), access_token="old-access-7391")
        api.server = self.server

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            result = await api.migrate_to_oauth(name="Home")

        log = "\n".join(captured.output)
        self.assertEqual(self.sent_body["access_token"], "old-access-7391")
        self.assertEqual(result["access_token"], "new-access-7391")
        self.assertEqual(result["refresh_token"], "new-refresh-7391")
        self.assertNotIn("7391", log)
        self.assertIn('"client_id": "homeassistant"', log)
        self.assertIn('"name": "Home"', log)
        self.assertIn("'token_type': 'Bearer', 'expires_in': 3600", log)
        self.assertIn("command=token transport=teslemetry result=success", log)

    async def test_signed_message_in_body(self) -> None:
        """A signed command carries its PIN readable inside the base64."""
        message = base64.b64encode(b"\x0a\x047391").decode()
        vehicle = self._fleet().vehicles.createFleet(VIN)

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            await vehicle.signed_command(message)

        log = "\n".join(captured.output)
        self.assertEqual(self.sent_body, {"routable_message": message})
        self.assertNotIn(message, log)
        self.assertIn("command=signed_command transport=fleet result=True", log)

    async def test_nested_names_ignore_case_and_separators(self) -> None:
        # The command result line logs "result" by itself, apart from the body.
        self.reply = {
            "result": [
                {"vin": VIN, "tokens": ["7391", "7392"], "pin_to_drive_enabled": True},
                {"Refresh-Token": "7391", "auth": {"clientSecret": "7391"}},
            ]
        }

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            result = await self._fleet().products()

        log = "\n".join(captured.output)
        self.assertEqual(result, self.reply)
        self.assertNotIn("7391", log)
        self.assertNotIn("7392", log)
        self.assertIn(f"'vin': '{VIN}'", log)
        self.assertIn("'pin_to_drive_enabled': True", log)

    async def test_deeply_nested_reply_is_still_returned(self) -> None:
        """Hiding secrets must not fail a request that succeeded."""
        self.reply_text = "[" * 3000 + "]" * 3000

        with self.assertLogs(LOGGER_NAME, level="DEBUG") as captured:
            result: Any = await self._fleet().products()

        self.assertIsInstance(result, list)
        self.assertIn(
            "command=products transport=fleet result=success",
            "\n".join(captured.output),
        )
