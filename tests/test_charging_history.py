"""Tests for typed Supercharger charging history parsing and pagination.

Covers piece 1 of HAT-14's plan: frozen dataclasses (ChargingSession,
ChargingFee, ChargingInvoice), bare and wrapped response shapes, tier usage
exclusion, tax-inclusive cost per currency, pagination from page 1 with
deduplication and newest-first ordering, single-date window fill-in, failed
page propagation, and InvalidResponse on malformed payloads.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api import (
    ChargingFee,
    ChargingInvoice,
    ChargingSession,
    Teslemetry,
    parse_charging_history,
)
from tesla_fleet_api.exceptions import InternalServerError, InvalidResponse
from tesla_fleet_api.tesla import (
    ChargingFee as TeslaChargingFee,
    ChargingInvoice as TeslaChargingInvoice,
    ChargingSession as TeslaChargingSession,
)
from tesla_fleet_api.tesla.charging import parse_charging_history_page
from tesla_fleet_api.teslemetry import (
    ChargingFee as TeslemetryChargingFee,
    ChargingInvoice as TeslemetryChargingInvoice,
    ChargingSession as TeslemetryChargingSession,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "charging_history_sample.json"


def _load_sample() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _fake_response(
    *,
    json_body: object,
    status: int = 200,
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.ok = 200 <= status < 300
    resp.content_type = "application/json"
    resp.url = "https://api.teslemetry.com/api/1/dx/charging/history"
    resp.headers = {}
    resp.json = AsyncMock(return_value=json_body)
    resp.text = AsyncMock(return_value=json.dumps(json_body))
    return resp


def _make_api(responses: list[MagicMock]) -> tuple[Teslemetry, list[dict[str, Any]]]:
    calls: list[dict[str, Any]] = []
    remaining = iter(responses)

    @asynccontextmanager
    async def _ctx(method: str, url: str, **kwargs: Any):
        calls.append(
            {"method": method, "url": url, "params": dict(kwargs.get("params", {}))}
        )
        yield next(remaining)

    session = MagicMock()
    session.request = MagicMock(side_effect=_ctx)
    return Teslemetry(session=session, access_token="token"), calls


class ChargingHistoryImportsTests(IsolatedAsyncioTestCase):
    async def test_public_exports_and_frozen_dataclasses(self) -> None:
        self.assertIs(ChargingSession, TeslaChargingSession)
        self.assertIs(ChargingSession, TeslemetryChargingSession)
        self.assertIs(ChargingFee, TeslaChargingFee)
        self.assertIs(ChargingFee, TeslemetryChargingFee)
        self.assertIs(ChargingInvoice, TeslaChargingInvoice)
        self.assertIs(ChargingInvoice, TeslemetryChargingInvoice)

        sessions = parse_charging_history(_load_sample())
        session = sessions[0]
        with self.assertRaises(FrozenInstanceError):
            session.vin = "other"  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            session.fees[0].total_due = 0.0  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            session.invoices[0].content_id = "other"  # type: ignore[misc]


class ChargingHistoryParsingTests(IsolatedAsyncioTestCase):
    async def test_fixture_tiers_not_added_and_tax_inclusive_costs(self) -> None:
        sample = _load_sample()
        sessions = parse_charging_history(sample)

        self.assertEqual(len(sessions), 6)
        # Sessions 3-6 carry non-zero usageTier1/usageTier2; energy uses usageBase only.
        self.assertEqual(
            [s.energy for s in sessions],
            [34.928, 45.047, 52.0, 49.0, 34.0, 55.0],
        )
        self.assertAlmostEqual(
            sum(s.energy for s in sessions if s.energy is not None),
            269.975,
            places=6,
        )
        # Costs use tax-inclusive totalDue, not netDue.
        self.assertEqual(
            [s.costs for s in sessions],
            [
                {"AUD": 19.55},
                {"AUD": 26.57},
                {"AUD": 33.8},
                {"AUD": 27.44},
                {"AUD": 23.12},
                {"AUD": 34.65},
            ],
        )
        self.assertAlmostEqual(
            sum(s.costs["AUD"] for s in sessions),
            165.13,
            places=6,
        )

        first = sessions[0]
        self.assertEqual(first.session_id, "session-1")
        self.assertEqual(first.vin, "vin-1")
        self.assertEqual(first.site_location_name, "site-1")
        self.assertEqual(first.country_code, "AU")
        self.assertEqual(first.billing_type, "IMMEDIATE")
        self.assertEqual(first.vehicle_make_type, "TSLA")
        self.assertEqual(
            first.charge_start_date_time,
            datetime(2025, 9, 23, 6, 11, 14, tzinfo=timezone(timedelta(hours=10))),
        )
        self.assertEqual(len(first.fees), 2)
        self.assertEqual(first.fees[0].fee_type, "CHARGING")
        self.assertEqual(first.fees[0].net_due, 17.77)
        self.assertEqual(first.fees[1].fee_type, "CONGESTION")
        self.assertEqual(first.fees[1].pricing_type, "NO_CHARGE")
        self.assertEqual(len(first.invoices), 1)
        self.assertEqual(first.invoices[0].content_id, "content-1")
        self.assertEqual(first.invoices[0].file_name, "file-1")
        self.assertEqual(first.invoices[0].invoice_type, "IMMEDIATE")

    async def test_wrapped_and_bare_shapes_parse_identically(self) -> None:
        bare = _load_sample()
        wrapped = {"response": bare}

        bare_sessions, bare_total = parse_charging_history_page(bare)
        wrapped_sessions, wrapped_total = parse_charging_history_page(wrapped)

        self.assertEqual(bare_total, 6)
        self.assertEqual(wrapped_total, 6)
        self.assertEqual(bare_sessions, wrapped_sessions)

    async def test_empty_and_null_data_with_zero_total(self) -> None:
        self.assertEqual(
            parse_charging_history_page({"data": None, "totalResults": 0}),
            ([], 0),
        )
        self.assertEqual(
            parse_charging_history_page(
                {"response": {"data": None, "totalResults": 0}}
            ),
            ([], 0),
        )
        self.assertEqual(
            parse_charging_history_page({"data": [], "totalResults": 0}),
            ([], 0),
        )

    async def test_energy_and_cost_edge_cases(self) -> None:
        payload = {
            "data": [
                {
                    "sessionId": 1001,
                    "vin": "vin-1",
                    "fees": [
                        {
                            "sessionFeeId": 2001,
                            "feeType": "CHARGING",
                            "currencyCode": "USD",
                            "usageBase": 18,
                            "totalDue": 9.5,
                            "uom": "min",
                        }
                    ],
                },
                {
                    "sessionId": "free-session",
                    "vin": "vin-1",
                    "fees": [
                        {
                            "sessionFeeId": "fee-free",
                            "feeType": "CHARGING",
                            "currencyCode": "AUD",
                            "usageBase": 12.5,
                            "totalDue": 0,
                            "uom": "kwh",
                        }
                    ],
                },
                {
                    "sessionId": "no-fees-yet",
                    "vin": "vin-1",
                    "fees": [],
                },
                {
                    "sessionId": "two-currencies",
                    "vin": "vin-1",
                    "fees": [
                        {
                            "sessionFeeId": "fee-aud",
                            "feeType": "CHARGING",
                            "currencyCode": "AUD",
                            "usageBase": 20.0,
                            "totalDue": 12.34,
                            "uom": "kwh",
                        },
                        {
                            "sessionFeeId": "fee-usd",
                            "feeType": "CONGESTION",
                            "currencyCode": "USD",
                            "usageBase": 5,
                            "totalDue": 2.5,
                            "uom": "min",
                        },
                    ],
                },
            ],
            "totalResults": 4,
        }

        sessions = parse_charging_history(payload)
        by_minute, free_session, no_fees, two_currencies = sessions

        # Integer session/fee IDs normalize to strings.
        self.assertEqual(by_minute.session_id, "1001")
        self.assertEqual(by_minute.fees[0].session_fee_id, "2001")
        # Billed by the minute -> energy is None, cost still recorded.
        self.assertIsNone(by_minute.energy)
        self.assertEqual(by_minute.costs, {"USD": 9.5})

        # Free session -> cost is 0.0 in its currency.
        self.assertEqual(free_session.energy, 12.5)
        self.assertEqual(free_session.costs, {"AUD": 0.0})

        # No fees yet -> energy None, costs empty.
        self.assertIsNone(no_fees.energy)
        self.assertEqual(no_fees.costs, {})

        # Two currencies -> never added together.
        self.assertEqual(two_currencies.energy, 20.0)
        self.assertEqual(two_currencies.costs, {"AUD": 12.34, "USD": 2.5})

    async def test_unknown_and_malformed_shapes_raise_invalid_response(self) -> None:
        bad_payloads: list[Any] = [
            None,
            [],
            "ok",
            {},
            {"unexpected": True},
            {"response": None},
            {"response": []},
            {"response": {}},
            {"data": None},
            {"data": None, "totalResults": 2},
            {"data": "not-a-list", "totalResults": 1},
            {"data": ["not-a-dict"], "totalResults": 1},
            {"data": [{"vin": "vin-1"}], "totalResults": 1},
            {"data": [{"sessionId": "s1", "chargeStartDateTime": "not-a-date"}]},
            {"data": [{"sessionId": "s1", "fees": "bad"}]},
            {"data": [{"sessionId": "s1", "invoices": "bad"}]},
            {"data": [], "totalResults": -1},
            {"data": [], "totalResults": True},
        ]

        for bad in bad_payloads:
            with self.subTest(payload=bad):
                with self.assertRaises(InvalidResponse):
                    parse_charging_history_page(bad)


class ChargingSessionsHistoryPaginationTests(IsolatedAsyncioTestCase):
    async def test_pages_from_one_dedupes_and_orders_newest_first(self) -> None:
        sample = _load_sample()
        items = sample["data"]
        # Page 1 has items 0..4; page 2 repeats item 4 (overlap) and has item 5.
        # Put page 1 in slightly shuffled order to verify newest-first sorting.
        page1 = {
            "data": [items[2], items[0], items[1], items[3], items[4]],
            "totalResults": 6,
        }
        page2 = {"data": [items[4], items[5]], "totalResults": 6}
        api, calls = _make_api(
            [_fake_response(json_body=page1), _fake_response(json_body=page2)]
        )

        sessions = await api.charging.sessions_history(page_size=5)

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["params"], {"pageNo": 1, "pageSize": 5})
        self.assertEqual(calls[1]["params"], {"pageNo": 2, "pageSize": 5})
        self.assertEqual(
            [s.session_id for s in sessions],
            [
                "session-1",
                "session-2",
                "session-3",
                "session-4",
                "session-5",
                "session-6",
            ],
        )

    async def test_stops_after_exact_page_multiple_using_total_results(self) -> None:
        sample = _load_sample()
        page1 = {"data": sample["data"][:5], "totalResults": 5}
        api, calls = _make_api([_fake_response(json_body=page1)])

        sessions = await api.charging.sessions_history(page_size=5)

        self.assertEqual(len(calls), 1)
        self.assertEqual(len(sessions), 5)

    async def test_stops_on_null_data_page_when_total_results_omitted(self) -> None:
        sample = _load_sample()
        page1 = {"data": sample["data"][:5]}
        page2 = {"data": None, "totalResults": 0}
        api, calls = _make_api(
            [_fake_response(json_body=page1), _fake_response(json_body=page2)]
        )

        sessions = await api.charging.sessions_history(page_size=5)

        self.assertEqual(len(calls), 2)
        self.assertEqual(len(sessions), 5)

    async def test_failed_page_fails_entire_call(self) -> None:
        sample = _load_sample()
        page1 = {"data": sample["data"][:5], "totalResults": 6}
        page2_err = _fake_response(
            json_body={"error": "server error"},
            status=500,
        )
        api, calls = _make_api([_fake_response(json_body=page1), page2_err])

        with self.assertRaises(InternalServerError):
            await api.charging.sessions_history(page_size=5)

        self.assertEqual(len(calls), 2)

    async def test_one_date_fills_in_the_other(self) -> None:
        empty = {"data": None, "totalResults": 0}

        # Only start given -> endTime filled with current UTC timestamp.
        api_start, calls_start = _make_api([_fake_response(json_body=empty)])
        before = datetime.now(UTC).replace(microsecond=0)
        await api_start.charging.sessions_history(
            start=datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)
        )
        after = datetime.now(UTC)

        params = calls_start[0]["params"]
        self.assertEqual(params["startTime"], "2025-01-01T00:00:00Z")
        self.assertIn("endTime", params)
        parsed_end = datetime.fromisoformat(params["endTime"])
        self.assertGreaterEqual(parsed_end, before)
        self.assertLessEqual(parsed_end, after + timedelta(seconds=1))

        # Only end given -> startTime filled with epoch UTC.
        api_end, calls_end = _make_api([_fake_response(json_body=empty)])
        await api_end.charging.sessions_history(end="2025-06-01T00:00:00Z")
        params_end = calls_end[0]["params"]
        self.assertEqual(params_end["startTime"], "1970-01-01T00:00:00Z")
        self.assertEqual(params_end["endTime"], "2025-06-01T00:00:00Z")

        # Neither given -> neither sent.
        api_none, calls_none = _make_api([_fake_response(json_body=empty)])
        await api_none.charging.sessions_history(vin="vin-1")
        params_none = calls_none[0]["params"]
        self.assertEqual(params_none, {"vin": "vin-1", "pageNo": 1, "pageSize": 50})

    async def test_invalid_page_size_rejected_before_request(self) -> None:
        api, calls = _make_api([])
        for bad_size in (0, -1, 51, True):
            with self.subTest(page_size=bad_size):
                with self.assertRaises(ValueError):
                    await api.charging.sessions_history(page_size=bad_size)
        self.assertEqual(calls, [])

    async def test_existing_history_method_unchanged(self) -> None:
        sample = _load_sample()
        api, calls = _make_api([_fake_response(json_body=sample)])

        raw = await api.charging.history(vin="vin-1", pageNo=1, pageSize=50)

        self.assertEqual(raw, sample)
        self.assertEqual(
            calls[0]["params"],
            {"vin": "vin-1", "pageNo": 1, "pageSize": 50},
        )
