from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, cast

from tesla_fleet_api.const import Method
from tesla_fleet_api.exceptions import InvalidResponse

if TYPE_CHECKING:
    from tesla_fleet_api.tesla.fleet import TeslaFleetApi

# Tesla rejects pageSize > 50 with HTTP 400 "Invalid page size".
_MAX_PAGE_SIZE = 50
# Tesla ignores startTime/endTime unless both are sent; epoch covers all history.
_DEFAULT_START_TIME = "1970-01-01T00:00:00Z"
_MIN_UTC = datetime.min.replace(tzinfo=UTC)


def _parse_optional_str(mapping: dict[str, Any], key: str) -> str | None:
    if key not in mapping or mapping[key] is None:
        return None
    value = mapping[key]
    if not isinstance(value, str):
        raise InvalidResponse(f"Expected string for charging history field {key!r}")
    return value


def _parse_optional_id(mapping: dict[str, Any], key: str) -> str | None:
    if key not in mapping or mapping[key] is None:
        return None
    value = mapping[key]
    if isinstance(value, str):
        return value or None
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    raise InvalidResponse(f"Expected string or int for charging history field {key!r}")


def _parse_optional_float(mapping: dict[str, Any], key: str) -> float | None:
    if key not in mapping or mapping[key] is None:
        return None
    value = mapping[key]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    raise InvalidResponse(f"Expected number for charging history field {key!r}")


def _parse_optional_bool(mapping: dict[str, Any], key: str) -> bool | None:
    if key not in mapping or mapping[key] is None:
        return None
    value = mapping[key]
    if isinstance(value, bool):
        return value
    raise InvalidResponse(f"Expected bool for charging history field {key!r}")


def _parse_optional_datetime(mapping: dict[str, Any], key: str) -> datetime | None:
    if key not in mapping or mapping[key] is None:
        return None
    value = mapping[key]
    if not isinstance(value, str):
        raise InvalidResponse(
            f"Expected ISO-8601 string for charging history field {key!r}"
        )
    try:
        return datetime.fromisoformat(value)
    except ValueError as err:
        raise InvalidResponse(
            f"Invalid ISO-8601 timestamp for charging history field {key!r}: {value!r}"
        ) from err


def _format_timestamp(value: datetime | str) -> str:
    if isinstance(value, str):
        if not value:
            raise ValueError("Timestamp string must not be empty")
        return value
    dt = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _session_sort_key(session: ChargingSession) -> tuple[bool, datetime]:
    dt = session.charge_start_date_time or session.charge_stop_date_time
    if dt is None:
        return (False, _MIN_UTC)
    utc_dt = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return (True, utc_dt)


@dataclass(frozen=True, slots=True)
class ChargingInvoice:
    """One invoice attached to a Supercharger session."""

    file_name: str | None
    content_id: str | None
    invoice_type: str | None
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChargingFee:
    """One fee line item on a Supercharger session."""

    session_fee_id: str | None
    fee_type: str | None
    currency_code: str | None
    pricing_type: str | None
    uom: str | None
    rate_base: float | None
    usage_base: float | None
    total_base: float | None
    total_due: float | None
    net_due: float | None
    is_paid: bool | None
    status: str | None
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChargingSession:
    """One Supercharger session from ``/api/1/dx/charging/history``."""

    session_id: str
    vin: str | None
    site_location_name: str | None
    charge_start_date_time: datetime | None
    charge_stop_date_time: datetime | None
    unlatch_date_time: datetime | None
    country_code: str | None
    billing_type: str | None
    vehicle_make_type: str | None
    fees: tuple[ChargingFee, ...]
    invoices: tuple[ChargingInvoice, ...]
    raw: dict[str, Any]

    @property
    def energy(self) -> float | None:
        """Total kWh billed on ``CHARGING`` fees, or ``None`` if not billed in kWh.

        Uses ``usage_base`` only; Tesla's tier usage figures repeat subsets of
        ``usage_base`` and must not be added to it.
        """
        total = Decimal("0")
        found = False
        for fee in self.fees:
            if (
                fee.fee_type is not None
                and fee.fee_type.upper() == "CHARGING"
                and fee.uom is not None
                and fee.uom.lower() == "kwh"
                and fee.usage_base is not None
            ):
                total += Decimal(str(fee.usage_base))
                found = True
        return float(total) if found else None

    @property
    def costs(self) -> dict[str, float]:
        """Tax-inclusive billed cost (``total_due``) summed per currency code.

        Currencies are never combined. Returns an empty dict when no fee has a
        currency and ``total_due`` yet, and ``{currency: 0.0}`` for a free
        session whose fees report ``totalDue: 0``.
        """
        totals: dict[str, Decimal] = {}
        for fee in self.fees:
            if fee.currency_code and fee.total_due is not None:
                currency = fee.currency_code.strip().upper()
                if currency:
                    totals[currency] = totals.get(currency, Decimal("0")) + Decimal(
                        str(fee.total_due)
                    )
        return {currency: float(amount) for currency, amount in totals.items()}


def _parse_invoice(item: Any) -> ChargingInvoice:
    if not isinstance(item, dict):
        raise InvalidResponse("Charging invoice entry must be an object")
    entry = cast("dict[str, Any]", item)
    return ChargingInvoice(
        file_name=_parse_optional_str(entry, "fileName"),
        content_id=_parse_optional_id(entry, "contentId"),
        invoice_type=_parse_optional_str(entry, "invoiceType"),
        raw=entry,
    )


def _parse_fee(item: Any) -> ChargingFee:
    if not isinstance(item, dict):
        raise InvalidResponse("Charging fee entry must be an object")
    entry = cast("dict[str, Any]", item)
    return ChargingFee(
        session_fee_id=_parse_optional_id(entry, "sessionFeeId"),
        fee_type=_parse_optional_str(entry, "feeType"),
        currency_code=_parse_optional_str(entry, "currencyCode"),
        pricing_type=_parse_optional_str(entry, "pricingType"),
        uom=_parse_optional_str(entry, "uom"),
        rate_base=_parse_optional_float(entry, "rateBase"),
        usage_base=_parse_optional_float(entry, "usageBase"),
        total_base=_parse_optional_float(entry, "totalBase"),
        total_due=_parse_optional_float(entry, "totalDue"),
        net_due=_parse_optional_float(entry, "netDue"),
        is_paid=_parse_optional_bool(entry, "isPaid"),
        status=_parse_optional_str(entry, "status"),
        raw=entry,
    )


def _parse_session(item: Any) -> ChargingSession:
    if not isinstance(item, dict):
        raise InvalidResponse("Charging session entry must be an object")
    entry = cast("dict[str, Any]", item)
    session_id = _parse_optional_id(entry, "sessionId")
    if session_id is None:
        raise InvalidResponse("Charging session is missing required 'sessionId'")

    fees_raw = entry.get("fees") if "fees" in entry else None
    if fees_raw is None:
        fees: tuple[ChargingFee, ...] = ()
    elif isinstance(fees_raw, list):
        fees = tuple(_parse_fee(fee) for fee in cast("list[Any]", fees_raw))
    else:
        raise InvalidResponse("Charging session 'fees' must be a list")

    invoices_raw = entry.get("invoices") if "invoices" in entry else None
    if invoices_raw is None:
        invoices: tuple[ChargingInvoice, ...] = ()
    elif isinstance(invoices_raw, list):
        invoices = tuple(
            _parse_invoice(invoice) for invoice in cast("list[Any]", invoices_raw)
        )
    else:
        raise InvalidResponse("Charging session 'invoices' must be a list")

    return ChargingSession(
        session_id=session_id,
        vin=_parse_optional_str(entry, "vin"),
        site_location_name=_parse_optional_str(entry, "siteLocationName"),
        charge_start_date_time=_parse_optional_datetime(entry, "chargeStartDateTime"),
        charge_stop_date_time=_parse_optional_datetime(entry, "chargeStopDateTime"),
        unlatch_date_time=_parse_optional_datetime(entry, "unlatchDateTime"),
        country_code=_parse_optional_str(entry, "countryCode"),
        billing_type=_parse_optional_str(entry, "billingType"),
        vehicle_make_type=_parse_optional_str(entry, "vehicleMakeType"),
        fees=fees,
        invoices=invoices,
        raw=entry,
    )


def parse_charging_history_page(
    payload: Any,
) -> tuple[list[ChargingSession], int | None]:
    """Parse one ``/api/1/dx/charging/history`` response page.

    Accepts both the bare ``{"data": [...], "totalResults": n}`` shape returned
    live and the ``{"response": {"data": [...], "totalResults": n}}`` wrapper
    shown in Tesla's documentation. Raises :class:`InvalidResponse` for a
    ``None`` body or any unrecognized shape.
    """
    if not isinstance(payload, dict):
        raise InvalidResponse("Charging history response must be a JSON object")
    envelope = cast("dict[str, Any]", payload)

    if "response" in envelope:
        inner = envelope["response"]
        if not isinstance(inner, dict):
            raise InvalidResponse(
                "Charging history 'response' wrapper must be a JSON object"
            )
        body = cast("dict[str, Any]", inner)
    else:
        body = envelope

    if "data" not in body:
        raise InvalidResponse("Charging history response is missing 'data'")

    total_results: int | None = None
    if "totalResults" in body and body["totalResults"] is not None:
        raw_total = body["totalResults"]
        if (
            isinstance(raw_total, bool)
            or not isinstance(raw_total, int)
            or raw_total < 0
        ):
            raise InvalidResponse(
                "Charging history 'totalResults' must be a non-negative integer"
            )
        total_results = raw_total

    raw_data = body["data"]
    if raw_data is None:
        # Tesla returns {"data": null, "totalResults": 0} for empty windows and
        # pages past the end of history.
        if total_results == 0:
            return [], 0
        raise InvalidResponse(
            "Charging history 'data' is null without totalResults == 0"
        )

    if not isinstance(raw_data, list):
        raise InvalidResponse("Charging history 'data' must be a list")

    sessions = [_parse_session(item) for item in cast("list[Any]", raw_data)]
    return sessions, total_results


def parse_charging_history(payload: Any) -> list[ChargingSession]:
    """Parse one ``/api/1/dx/charging/history`` payload into typed sessions."""
    sessions, _ = parse_charging_history_page(payload)
    return sessions


class Charging:
    """Class describing the Tesla Fleet API charging endpoints."""

    def __init__(self, parent: "TeslaFleetApi") -> None:
        self._request = parent._request  # pyright: ignore[reportPrivateUsage]

    async def history(
        self,
        vin: str | None = None,
        startTime: str | None = None,
        endTime: str | None = None,
        pageNo: int | None = None,
        pageSize: int | None = None,
        sortBy: str | None = None,
        sortOrder: str | None = None,
    ) -> dict[str, Any]:
        """Returns the paginated charging history."""
        return await self._request(
            Method.GET,
            "api/1/dx/charging/history",
            {
                "vin": vin,
                "startTime": startTime,
                "endTime": endTime,
                "pageNo": pageNo,
                "pageSize": pageSize,
                "sortBy": sortBy,
                "sortOrder": sortOrder,
            },
        )

    async def sessions_history(
        self,
        vin: str | None = None,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        page_size: int = _MAX_PAGE_SIZE,
    ) -> list[ChargingSession]:
        """Read every page of Supercharger history as typed sessions.

        Pages from ``pageNo=1`` with ``pageSize`` (max 50) without sending
        ``sortBy`` or ``sortOrder`` (which Tesla rejects or ignores). When only
        one of ``start`` or ``end`` is given, the other is filled in because
        Tesla applies date filtering only when both are present. Any failed
        page fails the whole call. Returns deduplicated sessions ordered newest
        first.
        """
        if isinstance(page_size, bool) or page_size < 1 or page_size > _MAX_PAGE_SIZE:
            raise ValueError(f"page_size must be between 1 and {_MAX_PAGE_SIZE}")

        start_str: str | None = None
        end_str: str | None = None
        if start is not None or end is not None:
            start_str = (
                _format_timestamp(start) if start is not None else _DEFAULT_START_TIME
            )
            end_str = (
                _format_timestamp(end)
                if end is not None
                else _format_timestamp(datetime.now(UTC))
            )

        sessions: list[ChargingSession] = []
        seen_ids: set[str] = set()
        page_no = 1

        while True:
            payload = await self.history(
                vin=vin,
                startTime=start_str,
                endTime=end_str,
                pageNo=page_no,
                pageSize=page_size,
            )
            page_sessions, total_results = parse_charging_history_page(payload)
            if not page_sessions:
                break

            added_new = False
            for session in page_sessions:
                if session.session_id not in seen_ids:
                    seen_ids.add(session.session_id)
                    sessions.append(session)
                    added_new = True

            if not added_new:
                break
            if len(page_sessions) < page_size:
                break
            if total_results is not None and page_no * page_size >= total_results:
                break
            page_no += 1

        sessions.sort(key=_session_sort_key, reverse=True)
        return sessions

    async def sessions(
        self,
        vin: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> dict[str, Any]:
        """Returns the charging session information including pricing and energy data. This endpoint is only available for business accounts that own a fleet of vehicles."""
        return await self._request(
            Method.GET,
            "api/1/dx/charging/sessions",
            {
                "vin": vin,
                "date_from": date_from,
                "date_to": date_to,
                "limit": limit,
                "offset": offset,
            },
        )


__all__ = [
    "Charging",
    "ChargingFee",
    "ChargingInvoice",
    "ChargingSession",
    "parse_charging_history",
    "parse_charging_history_page",
]
