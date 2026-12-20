"""Tests for the Tessie Fleet Telemetry WebSocket streaming client."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from tesla_fleet_api.exceptions import Forbidden, InvalidToken, TeslaFleetError
from tesla_fleet_api.tessie import TessieStream, TessieStreamVehicle
from tesla_fleet_api.tessie.stream import (
    decode_telemetry_data,
    decode_telemetry_value,
)


def test_decode_telemetry_value_types() -> None:
    """Proto3 JSON Value oneofs decode to native Python types."""
    assert decode_telemetry_value({"doubleValue": 81.45}) == pytest.approx(81.45)
    assert decode_telemetry_value({"floatValue": 21.5}) == pytest.approx(21.5)
    assert decode_telemetry_value({"intValue": 42}) == 42
    assert decode_telemetry_value({"longValue": "1734669959"}) == 1734669959
    assert decode_telemetry_value({"booleanValue": True}) is True
    assert decode_telemetry_value({"booleanValue": False}) is False
    assert decode_telemetry_value({"stringValue": "11270.940"}) == "11270.940"
    assert decode_telemetry_value(
        {"locationValue": {"latitude": 37.49, "longitude": -121.94}}
    ) == {"latitude": 37.49, "longitude": -121.94}
    assert decode_telemetry_value({"shiftStateValue": "ShiftStateP"}) == "ShiftStateP"
    assert decode_telemetry_value({"invalid": True}) is None
    assert decode_telemetry_value({}) is None


def test_decode_telemetry_data_batch() -> None:
    """A Fleet Telemetry data list decodes into a flat dict and ignores bad items."""
    raw = [
        {"key": "Soc", "value": {"doubleValue": 81.45}},
        {"key": "Locked", "value": {"booleanValue": True}},
        {"key": "Gear", "value": {"invalid": True}},
        "not-a-dict",
        {"key": "", "value": {"intValue": 1}},
    ]
    assert decode_telemetry_data(raw) == {
        "Soc": 81.45,
        "Locked": True,
        "Gear": None,
    }


def test_vehicle_listeners_unsubscribe_and_isolation() -> None:
    """Listeners fire, unsubscribe cleanly, and isolate callback exceptions."""
    stream = TessieStream(session=None, access_token="tok")  # type: ignore[arg-type]
    vehicle: TessieStreamVehicle = stream.get_vehicle("5YJ3E1EA7PF612648")

    batches: list[dict[str, Any]] = []
    soc_values: list[Any] = []

    def boom(_value: Any) -> None:
        raise RuntimeError("listener bug")

    def package_boom(_value: Any) -> None:
        raise InvalidToken()

    unsub_batch = vehicle.listen(batches.append)
    unsub_boom = vehicle.listen_field("Soc", boom)
    unsub_pkg_boom = vehicle.listen_field("Soc", package_boom)
    unsub_soc = vehicle.listen_field("Soc", soc_values.append)

    vehicle.handle_message(
        {
            "data": [
                {"key": "Soc", "value": {"doubleValue": 80.5}},
                {"key": "Locked", "value": {"booleanValue": True}},
            ],
            "vin": "5YJ3E1EA7PF612648",
            "isResend": False,
        }
    )

    assert batches == [{"Soc": 80.5, "Locked": True}]
    assert soc_values == [80.5]
    assert vehicle.values == {"Soc": 80.5, "Locked": True}

    unsub_batch()
    unsub_boom()
    unsub_pkg_boom()
    unsub_soc()

    vehicle.ingest({"Soc": 81.0})
    assert batches == [{"Soc": 80.5, "Locked": True}]
    assert soc_values == [80.5]
    assert vehicle.values["Soc"] == 81.0


async def _start_ws_server(
    handler: Any,
) -> tuple[web.AppRunner, str]:
    app = web.Application()
    app.router.add_get("/{vin}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    sockets = site._server.sockets  # type: ignore[union-attr]
    port = sockets[0].getsockname()[1]
    return runner, f"ws://127.0.0.1:{port}"


def test_websocket_stream_end_to_end_and_reconnect() -> None:
    """Connects with Bearer auth, decodes frames, reconnects on drop, and closes cleanly."""

    async def _run() -> None:
        seen_headers: list[str | None] = []
        connections = 0
        received_second = asyncio.Event()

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
                await ws.send_str(json.dumps({"connectivity": {"status": "CONNECTED"}}))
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
                await asyncio.sleep(5)
            return ws

        runner, server_url = await _start_ws_server(ws_handler)
        try:
            async with aiohttp.ClientSession() as session:
                stream = TessieStream(
                    session,
                    "secret-token",
                    server=server_url,
                    initial_backoff=0.05,
                    max_backoff=0.1,
                )
                vehicle = stream.get_vehicle("5YJ3E1EA7PF612648")

                soc_updates: list[float] = []
                locked_updates: list[bool] = []
                conn_events: list[dict[str, Any]] = []
                alert_events: list[list[dict[str, Any]]] = []
                error_events: list[list[dict[str, Any]]] = []
                ws_states: list[bool] = []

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

                assert seen_headers == ["Bearer secret-token", "Bearer secret-token"]
                assert soc_updates == [81.45]
                assert locked_updates == [True]
                assert conn_events == [{"status": "CONNECTED"}]
                assert alert_events == [[{"name": "SentryModeActive"}]]
                assert error_events == [[{"name": "TransientError"}]]
                assert ws_states[0] is True
                assert ws_states[-1] is False
                assert vehicle.connected is False
        finally:
            await runner.cleanup()

    asyncio.run(_run())


@pytest.mark.parametrize(
    ("status", "expected_type"),
    [(401, InvalidToken), (403, Forbidden)],
)
def test_websocket_stream_auth_error_stops_retrying(
    status: int, expected_type: type[TeslaFleetError]
) -> None:
    """HTTP 401/403 invokes on_auth_error and stops the reconnect loop."""

    async def _run() -> None:
        attempts = 0
        auth_errors: list[TeslaFleetError] = []
        done = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.StreamResponse:
            nonlocal attempts
            attempts += 1
            return web.Response(status=status)

        runner, server_url = await _start_ws_server(ws_handler)
        try:
            async with aiohttp.ClientSession() as session:

                def _on_auth(err: TeslaFleetError) -> None:
                    auth_errors.append(err)
                    done.set()

                stream = TessieStream(
                    session,
                    "bad-token",
                    server=server_url,
                    initial_backoff=0.05,
                    on_auth_error=_on_auth,
                )
                vehicle = stream.get_vehicle("5YJ3E1EA7PF612648")
                task = vehicle.start()
                await asyncio.wait_for(done.wait(), timeout=3.0)
                await asyncio.wait_for(task, timeout=3.0)

                assert attempts == 1
                assert len(auth_errors) == 1
                assert isinstance(auth_errors[0], expected_type)
                assert vehicle.connected is False
                assert vehicle.running is False
        finally:
            await runner.cleanup()

    asyncio.run(_run())


def test_websocket_stream_malformed_values_do_not_stop_stream() -> None:
    """Malformed numeric values are skipped and later valid frames still arrive."""

    async def _run() -> None:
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
            await asyncio.sleep(5)
            return ws

        runner, server_url = await _start_ws_server(ws_handler)
        try:
            async with aiohttp.ClientSession() as session:
                stream = TessieStream(session, "tok", server=server_url)
                vehicle = stream.get_vehicle("5YJ3E1EA7PF612648")
                soc_values: list[float] = []
                locked_values: list[bool] = []

                def _on_soc(val: float) -> None:
                    soc_values.append(val)
                    got_valid.set()

                vehicle.listen_field("Soc", _on_soc)
                vehicle.listen_field("Locked", locked_values.append)

                async with stream:
                    await asyncio.wait_for(got_valid.wait(), timeout=3.0)

                assert locked_values == [True]
                assert soc_values == [82.0]
        finally:
            await runner.cleanup()

    asyncio.run(_run())


def test_websocket_stream_backoff_grows_on_short_lived_connections() -> None:
    """Repeated immediate disconnects grow retry backoff instead of resetting."""

    async def _run() -> None:
        connect_times: list[float] = []
        third_connected = asyncio.Event()

        async def ws_handler(request: web.Request) -> web.WebSocketResponse:
            connect_times.append(asyncio.get_running_loop().time())
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if len(connect_times) >= 3:
                third_connected.set()
                await asyncio.sleep(5)
            else:
                await ws.close()
            return ws

        runner, server_url = await _start_ws_server(ws_handler)
        try:
            async with aiohttp.ClientSession() as session:
                stream = TessieStream(
                    session,
                    "tok",
                    server=server_url,
                    initial_backoff=0.1,
                    max_backoff=1.0,
                    backoff_reset_delay=10.0,
                )
                stream.get_vehicle("5YJ3E1EA7PF612648")

                async with stream:
                    await asyncio.wait_for(third_connected.wait(), timeout=3.0)

                assert len(connect_times) >= 3
                first_gap = connect_times[1] - connect_times[0]
                second_gap = connect_times[2] - connect_times[1]
                assert second_gap > first_gap * 1.4
        finally:
            await runner.cleanup()

    asyncio.run(_run())
