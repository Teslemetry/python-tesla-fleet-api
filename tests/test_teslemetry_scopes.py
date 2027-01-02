"""What a limited Teslemetry connection may not do."""

from unittest import IsolatedAsyncioTestCase, TestCase

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from tesla_fleet_api.const import Scope
from tesla_fleet_api.exceptions import Forbidden, InsufficientScope
from tesla_fleet_api.teslemetry import Teslemetry, missing_scopes

# The body as the Teslemetry API sends it.
INSUFFICIENT_SCOPE = {
    "response": None,
    "error": "insufficient_scope",
    "error_description": "This token's scope does not permit this action",
}
FAMILIES = (
    "navigation alerts climate charging media lock access software settings".split()
)
REQUESTED = (
    "vehicle_device_data vehicle_location vehicle_cmds energy_device_data energy_cmds"
).split()
METADATA = ["openid", "offline_access", "vehicle_charging_cmds", *REQUESTED]


def families(*names: str) -> str:
    return " ".join(f"vehicle_cmds:{name}" for name in names)


class InsufficientScopeTests(IsolatedAsyncioTestCase):
    async def test_refused_command_names_the_cause(self) -> None:
        async def refuse(_: web.Request) -> web.Response:
            return web.json_response(INSUFFICIENT_SCOPE, status=403)

        app = web.Application()
        app.router.add_route("*", "/{path:.*}", refuse)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        session = aiohttp.ClientSession()
        self.addAsyncCleanup(session.close)
        api = Teslemetry(
            session, access_token="token", server=str(server.make_url("")).rstrip("/")
        )

        with self.assertRaises(Forbidden) as ctx:
            await api.vehicles.create("5YJXCAE43LF123456").door_lock()
        self.assertIs(type(ctx.exception), InsufficientScope)
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.data, INSUFFICIENT_SCOPE)


class MissingScopesTests(TestCase):
    def test_no_token_scope_means_no_limit(self) -> None:
        requested = [*REQUESTED, "vehicle_cmds:lock", "automation_write"]
        self.assertEqual(missing_scopes(requested, METADATA, None), [])

    def test_data_and_energy_commands_come_from_metadata(self) -> None:
        metadata = ["vehicle_device_data", "vehicle_cmds", "energy_device_data"]
        for token_scope in (None, " ".join(REQUESTED)):
            with self.subTest(token_scope=token_scope):
                self.assertEqual(
                    missing_scopes(REQUESTED, metadata, token_scope),
                    [Scope.VEHICLE_LOCATION, Scope.ENERGY_CMDS],
                )

    def test_each_missing_family_is_named_alone(self) -> None:
        for off in FAMILIES:
            held = families(*(name for name in FAMILIES if name != off))
            for requested in (REQUESTED, [*REQUESTED, f"vehicle_cmds:{off}"]):
                with self.subTest(off=off, requested=requested):
                    self.assertEqual(
                        missing_scopes(requested, METADATA, held),
                        [Scope(f"vehicle_cmds:{off}")],
                    )

    def test_all_vehicle_commands_only_when_every_family_is_missing(self) -> None:
        self.assertEqual(
            missing_scopes(REQUESTED, METADATA, "vehicle_device_data"),
            [Scope.VEHICLE_CMDS],
        )

    def test_requested_family(self) -> None:
        requested = families("charging", "lock").split()
        self.assertEqual(missing_scopes(requested, METADATA, "vehicle_cmds"), [])
        self.assertEqual(
            missing_scopes(requested, METADATA, families("charging")),
            [Scope.VEHICLE_CMDS_LOCK],
        )

    def test_teslemetry_scopes_come_from_the_token(self) -> None:
        requested = (
            "activity_read activity_edit recording_read automation_read automation_write"
        ).split()
        self.assertEqual(
            missing_scopes(requested, METADATA, "activity_read automation_read"),
            [Scope.ACTIVITY_EDIT, Scope.RECORDING_READ, Scope.AUTOMATION_WRITE],
        )

    def test_sign_in_scopes_are_ignored(self) -> None:
        requested = ["openid", "email", "profile", "offline_access", "unknown"]
        self.assertEqual(missing_scopes(requested, [], "offline_access"), [])
