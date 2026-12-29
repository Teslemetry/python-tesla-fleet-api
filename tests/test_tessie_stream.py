"""Tests for the Tessie Fleet Telemetry WebSocket streaming client."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest import IsolatedAsyncioTestCase

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from tesla_fleet_api.exceptions import (
    Forbidden,
    InvalidToken,
    NotFound,
    TeslaFleetError,
)
from tesla_fleet_api.tessie import TessieStream, TessieStreamVehicle
from tesla_fleet_api.tessie.stream import (
    decode_telemetry_data,
    decode_telemetry_value,
)


class TessieStreamTests(IsolatedAsyncioTestCase):
    """Tests for TessieStream decoding, listeners, reconnects, and error handling."""

    VIN = "5YJXCAE43LF123456"

    async def _start_ws_server(self, handler: Any) -> str:
        app = web.Application()
        app.router.add_get("/{vin}", handler)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        return f"ws://{server.host}:{server.port}"

    def test_decode_telemetry_value_types(self) -> None:
        """Proto3 JSON Value oneofs decode to native Python types."""
        self.assertAlmostEqual(decode_telemetry_value({"doubleValue": 81.45}), 81.45)
        self.assertAlmostEqual(decode_telemetry_value({"floatValue": 21.5}), 21.5)
        self.assertEqual(decode_telemetry_value({"intValue": 42}), 42)
        self.assertEqual(
            decode_telemetry_value({"longValue": "1734669959"}), 1734669959
        )
        self.assertIs(decode_telemetry_value({"booleanValue": True}), True)
        self.assertIs(decode_telemetry_value({"booleanValue": False}), False)
        self.assertEqual(
            decode_telemetry_value({"stringValue": "11270.940"}), "11270.940"
        )
        self.assertEqual(
            decode_telemetry_value(
                {"locationValue": {"latitude": 37.49, "longitude": -121.94}}
            ),
            {"latitude": 37.49, "longitude": -121.94},
        )
        self.assertEqual(
            decode_telemetry_value({"shiftStateValue": "ShiftStateP"}),
            "ShiftStateP",
        )
        self.assertIsNone(decode_telemetry_value({"invalid": True}))
        self.assertIsNone(decode_telemetry_value({}))

    def test_decode_telemetry_data_batch(self) -> None:
        """A Fleet Telemetry data list decodes into a flat dict and ignores bad items."""
        raw = [
            {"key": "Soc", "value": {"doubleValue": 81.45}},
            {"key": "Locked", "value": {"booleanValue": True}},
            {"key": "Gear", "value": {"invalid": True}},
            "not-a-dict",
            {"key": "", "value": {"intValue": 1}},
        ]
        self.assertEqual(
            decode_telemetry_data(raw),
            {
                "Soc": 81.45,
                "Locked": True,
                "Gear": None,
            },
        )

    def test_vehicle_listeners_metadata_unsubscribe_and_isolation(self) -> None:
        """Listeners receive metadata, unsubscribe cleanly, and isolate callback errors."""
        stream = TessieStream(session=None, access_token="tok")  # type: ignore[arg-type]
        vehicle: TessieStreamVehicle = stream.get_vehicle(self.VIN)

        batches: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
        soc_values: list[Any] = []

        def boom(_value: Any) -> None:
            raise RuntimeError("listener bug")

        def package_boom(_value: Any) -> None:
            raise InvalidToken()

        unsub_batch = vehicle.listen(lambda data, meta: batches.append((data, meta)))
        unsub_boom = vehicle.listen_field("Soc", boom)
        unsub_pkg_boom = vehicle.listen_field("Soc", package_boom)
        unsub_soc = vehicle.listen_field("Soc", soc_values.append)

        vehicle.handle_message(
            {
                "data": [
                    {"key": "Soc", "value": {"doubleValue": 80.5}},
                    {"key": "Locked", "value": {"booleanValue": True}},
                ],
                "createdAt": "2026-12-20T04:46:05Z",
                "vin": self.VIN,
                "isResend": True,
            }
        )

        expected_meta = {
            "createdAt": "2026-12-20T04:46:05Z",
            "isResend": True,
            "vin": self.VIN,
        }
        self.assertEqual(batches, [({"Soc": 80.5, "Locked": True}, expected_meta)])
        self.assertEqual(vehicle.last_metadata, expected_meta)
        self.assertEqual(soc_values, [80.5])
        self.assertEqual(vehicle.values, {"Soc": 80.5, "Locked": True})

        unsub_batch()
        unsub_boom()
        unsub_pkg_boom()
        unsub_soc()

        vehicle.ingest({"Soc": 81.0})
        self.assertEqual(batches, [({"Soc": 80.5, "Locked": True}, expected_meta)])
        self.assertIsNone(vehicle.last_metadata)
        self.assertEqual(soc_values, [80.5])
        self.assertEqual(vehicle.values["Soc"], 81.0)

    async def test_websocket_stream_end_to_end_and_reconnect(self) -> None:
        """Connects with Bearer auth, decodes frames, reconnects on drop, and closes cleanly."""
        seen_headers: list[str | None] = []
        connections = 0
        received_second = asyncio.Event()
        connectivity_frame = {
            "vin": self.VIN,
            "connectionId": "913a422e-7169-48fa-a4a4-2eab9f12ab34",
            "status": "CONNECTED",
            "createdAt": "2026-12-20T04:46:05Z",
        }

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            nonlocal connections
            connections += 1
            seen_headers.append(request.headers.get("Authorization"))
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if connections == 1:
                await ws.send_str(
                    json.dumps(
                        {
                            "data": [
                                {"key": "Soc", "value": {"doubleValue": 81.45}},
                                {
                                    "key": "ChargerVoltage",
                                    "value": {"doubleValue": 225.2},
                                },
                            ],
                            "createdAt": "2026-12-20T04:46:05Z",
                            "vin": request.match_info["vin"],
                            "isResend": False,
                        }
                    )
                )
                await ws.send_str(json.dumps(connectivity_frame))
                await ws.send_str(
                    json.dumps({"alerts": [{"name": "SentryModeActive"}]})
                )
                await ws.send_str(json.dumps({"errors": [{"name": "TransientError"}]}))
                await ws.send_str("not-valid-json")
                await ws.close()
            else:
                await ws.send_str(
                    json.dumps(
                        {"data": [{"key": "Locked", "value": {"booleanValue": True}}]}
                    )
                )
                async for _ in ws:
                    pass
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(
                session,
                "secret-token",
                server=server_url,
                initial_backoff=0.05,
                max_backoff=0.1,
            )
            vehicle = stream.get_vehicle(self.VIN)

            batches: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
            soc_updates: list[float] = []
            locked_updates: list[bool] = []
            conn_events: list[dict[str, Any]] = []
            alert_events: list[list[dict[str, Any]]] = []
            error_events: list[list[dict[str, Any]]] = []
            ws_states: list[bool] = []

            vehicle.listen(lambda data, meta: batches.append((data, meta)))
            vehicle.listen_field("Soc", soc_updates.append)

            def _on_locked(val: bool) -> None:
                locked_updates.append(val)
                received_second.set()

            vehicle.listen_field("Locked", _on_locked)
            vehicle.listen_connectivity(conn_events.append)
            vehicle.listen_alerts(alert_events.append)
            vehicle.listen_errors(error_events.append)
            vehicle.listen_connection(ws_states.append)

            async with stream:
                await asyncio.wait_for(received_second.wait(), timeout=3.0)

            self.assertEqual(
                seen_headers, ["Bearer secret-token", "Bearer secret-token"]
            )
            self.assertEqual(
                batches[0],
                (
                    {"Soc": 81.45, "ChargerVoltage": 225.2},
                    {
                        "createdAt": "2026-12-20T04:46:05Z",
                        "isResend": False,
                        "vin": self.VIN,
                    },
                ),
            )
            self.assertEqual(batches[1], ({"Locked": True}, None))
            self.assertEqual(soc_updates, [81.45])
            self.assertEqual(locked_updates, [True])
            self.assertEqual(conn_events, [connectivity_frame])
            self.assertEqual(alert_events, [[{"name": "SentryModeActive"}]])
            self.assertEqual(error_events, [[{"name": "TransientError"}]])
            self.assertIs(ws_states[0], True)
            self.assertIs(ws_states[-1], False)
            self.assertIs(vehicle.connected, False)

    async def test_websocket_stream_handshake_errors_stop_retrying(self) -> None:
        """HTTP 401/403/404 invokes on_auth_error and stops the reconnect loop."""
        cases: list[tuple[int, type[TeslaFleetError]]] = [
            (401, InvalidToken),
            (403, Forbidden),
            (404, NotFound),
        ]
        for status, expected_type in cases:
            with self.subTest(status=status):
                attempts = 0
                auth_errors: list[TeslaFleetError] = []
                done = asyncio.Event()

                async def ws_handler(
                    request: web.Request, *, response_status: int = status
                ) -> web.StreamResponse:
                    nonlocal attempts
                    attempts += 1
                    return web.Response(status=response_status)

                server_url = await self._start_ws_server(ws_handler)
                async with aiohttp.ClientSession() as session:

                    def _on_auth(
                        err: TeslaFleetError,
                        *,
                        errors: list[TeslaFleetError] = auth_errors,
                        event: asyncio.Event = done,
                    ) -> None:
                        errors.append(err)
                        event.set()

                    stream = TessieStream(
                        session,
                        "bad-token",
                        server=server_url,
                        initial_backoff=0.05,
                        on_auth_error=_on_auth,
                    )
                    vehicle = stream.get_vehicle(self.VIN)
                    task = vehicle.start()
                    await asyncio.wait_for(done.wait(), timeout=3.0)
                    await asyncio.wait_for(task, timeout=3.0)

                    self.assertEqual(attempts, 1)
                    self.assertEqual(len(auth_errors), 1)
                    self.assertIsInstance(auth_errors[0], expected_type)
                    self.assertIs(vehicle.connected, False)
                    self.assertIs(vehicle.running, False)

    async def test_websocket_stream_policy_violation_close_stops_retrying(
        self,
    ) -> None:
        """WS close 1008 (Tessie invalid token / invalid VIN) stops the reconnect loop."""
        cases: list[tuple[str, type[TeslaFleetError]]] = [
            ("Invalid access token", InvalidToken),
            ("Access token required", InvalidToken),
            ("Invalid VIN", NotFound),
            ("Account disabled", Forbidden),
        ]
        for reason, expected_type in cases:
            with self.subTest(reason=reason):
                attempts = 0
                auth_errors: list[TeslaFleetError] = []
                done = asyncio.Event()

                async def ws_handler(
                    request: web.Request, *, close_reason: str = reason
                ) -> web.WebSocketResponse:
                    nonlocal attempts
                    attempts += 1
                    ws = web.WebSocketResponse()
                    await ws.prepare(request)
                    await ws.close(
                        code=aiohttp.WSCloseCode.POLICY_VIOLATION,
                        message=close_reason.encode(),
                    )
                    return ws

                server_url = await self._start_ws_server(ws_handler)
                async with aiohttp.ClientSession() as session:

                    def _on_auth(
                        err: TeslaFleetError,
                        *,
                        errors: list[TeslaFleetError] = auth_errors,
                        event: asyncio.Event = done,
                    ) -> None:
                        errors.append(err)
                        event.set()

                    stream = TessieStream(
                        session,
                        "bad-token",
                        server=server_url,
                        initial_backoff=0.05,
                        on_auth_error=_on_auth,
                    )
                    vehicle = stream.get_vehicle(self.VIN)
                    task = vehicle.start()
                    await asyncio.wait_for(done.wait(), timeout=3.0)
                    await asyncio.wait_for(task, timeout=3.0)

                    self.assertEqual(attempts, 1)
                    self.assertEqual(len(auth_errors), 1)
                    self.assertIsInstance(auth_errors[0], expected_type)
                    self.assertEqual(auth_errors[0].data, reason)
                    self.assertIs(vehicle.connected, False)
                    self.assertIs(vehicle.running, False)

    async def test_websocket_stream_malformed_values_do_not_stop_stream(self) -> None:
        """Malformed numeric values are skipped and later valid frames still arrive."""
        got_valid = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.send_str(
                json.dumps(
                    {
                        "data": [
                            {"key": "Soc", "value": {"doubleValue": None}},
                            {"key": "Odometer", "value": {"intValue": "not-an-int"}},
                            {"key": "Locked", "value": {"booleanValue": True}},
                        ]
                    }
                )
            )
            await ws.send_str(
                json.dumps(
                    {
                        "data": [
                            {"key": "Soc", "value": {"doubleValue": 82.0}},
                        ]
                    }
                )
            )
            async for _ in ws:
                pass
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(session, "tok", server=server_url)
            vehicle = stream.get_vehicle(self.VIN)
            soc_values: list[float] = []
            locked_values: list[bool] = []

            def _on_soc(val: float) -> None:
                soc_values.append(val)
                got_valid.set()

            vehicle.listen_field("Soc", _on_soc)
            vehicle.listen_field("Locked", locked_values.append)

            async with stream:
                await asyncio.wait_for(got_valid.wait(), timeout=3.0)

            self.assertEqual(locked_values, [True])
            self.assertEqual(soc_values, [82.0])

    async def test_websocket_stream_backoff_grows_on_short_lived_connections(
        self,
    ) -> None:
        """Repeated immediate disconnects grow retry backoff instead of resetting."""
        connect_times: list[float] = []
        third_connected = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            connect_times.append(asyncio.get_running_loop().time())
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if len(connect_times) >= 3:
                third_connected.set()
                async for _ in ws:
                    pass
            else:
                await ws.close()
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(
                session,
                "tok",
                server=server_url,
                initial_backoff=0.1,
                max_backoff=1.0,
                backoff_reset_delay=10.0,
            )
            stream.get_vehicle(self.VIN)

            async with stream:
                await asyncio.wait_for(third_connected.wait(), timeout=3.0)

            self.assertGreaterEqual(len(connect_times), 3)
            first_gap = connect_times[1] - connect_times[0]
            second_gap = connect_times[2] - connect_times[1]
            self.assertGreater(second_gap, first_gap * 1.4)

    async def test_websocket_stream_logs_non_terminal_close(self) -> None:
        """Non-terminal server CLOSE frames are logged at DEBUG with close code."""
        connections = 0
        reconnected = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            nonlocal connections
            connections += 1
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if connections == 1:
                await ws.close(code=1001, message=b"going away")
            else:
                reconnected.set()
                async for _ in ws:
                    pass
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(
                session,
                "tok",
                server=server_url,
                initial_backoff=0.05,
                max_backoff=0.1,
            )
            stream.get_vehicle(self.VIN)

            with self.assertLogs("tesla_fleet_api", level="DEBUG") as cm:
                async with stream:
                    await asyncio.wait_for(reconnected.wait(), timeout=3.0)

            self.assertTrue(
                any(
                    f"Tessie stream closed for {self.VIN} (code 1001: going away)"
                    in line
                    for line in cm.output
                ),
                cm.output,
            )

    async def test_websocket_stream_logs_frames(self) -> None:
        """Received TEXT frames are logged at DEBUG with their raw payload."""
        sent_frame = {
            "data": [{"key": "Soc", "value": {"doubleValue": 81.45}}],
            "vin": self.VIN,
        }
        received = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.send_str("not-valid-json")
            await ws.send_str(json.dumps(sent_frame))
            async for _ in ws:
                pass
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(
                session,
                "tok",
                server=server_url,
                initial_backoff=0.05,
                max_backoff=0.1,
            )
            vehicle = stream.get_vehicle(self.VIN)
            vehicle.listen_field("Soc", lambda _value: received.set())

            with self.assertLogs("tesla_fleet_api", level="DEBUG") as cm:
                async with stream:
                    await asyncio.wait_for(received.wait(), timeout=3.0)

            self.assertTrue(
                any(
                    f"Ignoring non-JSON Tessie stream frame for {self.VIN}: not-valid-json"
                    in line
                    for line in cm.output
                ),
                cm.output,
            )
            self.assertTrue(
                any(
                    f"Tessie stream frame for {self.VIN}: {json.dumps(sent_frame)}"
                    in line
                    for line in cm.output
                ),
                cm.output,
            )

    async def test_websocket_stream_reconnects_immediately_after_stable_clean_close(
        self,
    ) -> None:
        """Clean CLOSE frames (1000, 1001, empty code 0) and transport EOF reconnect without sleeping."""
        for close_mode in (aiohttp.WSCloseCode.OK, 0, "eof"):
            with self.subTest(close_mode=close_mode):
                closed_at: float | None = None
                reconnected_at: float | None = None
                first_connected = asyncio.Event()
                reconnected = asyncio.Event()

                async def ws_handler(
                    request: web.Request,
                    mode: int | str = close_mode,
                    connected_ev: asyncio.Event = first_connected,
                    reconnected_ev: asyncio.Event = reconnected,
                ) -> web.WebSocketResponse:
                    nonlocal closed_at, reconnected_at
                    ws = web.WebSocketResponse()
                    await ws.prepare(request)
                    if closed_at is None:
                        await connected_ev.wait()
                        await asyncio.sleep(0.06)
                        closed_at = asyncio.get_running_loop().time()
                        if mode == "eof":
                            assert request.transport is not None
                            request.transport.close()
                        elif mode == 0:
                            assert ws._writer is not None
                            await ws._writer.send_frame(b"", aiohttp.WSMsgType.CLOSE)
                        else:
                            await ws.close(code=int(mode))
                    else:
                        reconnected_at = asyncio.get_running_loop().time()
                        reconnected_ev.set()
                        async for _ in ws:
                            pass
                    return ws

                server_url = await self._start_ws_server(ws_handler)
                async with aiohttp.ClientSession() as session:
                    stream = TessieStream(
                        session,
                        "tok",
                        server=server_url,
                        initial_backoff=1.0,
                        max_backoff=5.0,
                        backoff_reset_delay=0.05,
                    )
                    vehicle = stream.get_vehicle(self.VIN)
                    vehicle.listen_connection(
                        lambda connected, ev=first_connected: (
                            ev.set() if connected else None
                        )
                    )

                    async with stream:
                        await asyncio.wait_for(reconnected.wait(), timeout=2.0)

                    assert closed_at is not None and reconnected_at is not None
                    self.assertLess(reconnected_at - closed_at, 0.5)

    async def test_websocket_stream_backs_off_on_error_close_code(self) -> None:
        """A non-clean CLOSE code (e.g. 1011) still waits initial_backoff even if stable."""
        closed_at: float | None = None
        reconnected_at: float | None = None
        first_connected = asyncio.Event()
        reconnected = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            nonlocal closed_at, reconnected_at
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if closed_at is None:
                await first_connected.wait()
                await asyncio.sleep(0.06)
                closed_at = asyncio.get_running_loop().time()
                await ws.close(code=1011)
            else:
                reconnected_at = asyncio.get_running_loop().time()
                reconnected.set()
                async for _ in ws:
                    pass
            return ws

        server_url = await self._start_ws_server(ws_handler)
        async with aiohttp.ClientSession() as session:
            stream = TessieStream(
                session,
                "tok",
                server=server_url,
                initial_backoff=0.2,
                max_backoff=1.0,
                backoff_reset_delay=0.05,
            )
            vehicle = stream.get_vehicle(self.VIN)
            vehicle.listen_connection(
                lambda connected: first_connected.set() if connected else None
            )

            async with stream:
                await asyncio.wait_for(reconnected.wait(), timeout=2.0)

            assert closed_at is not None and reconnected_at is not None
            self.assertGreaterEqual(reconnected_at - closed_at, 0.15)
