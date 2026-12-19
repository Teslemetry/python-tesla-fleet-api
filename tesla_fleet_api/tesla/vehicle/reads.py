"""Read types a :class:`~tesla_fleet_api.router.VehicleRouter` runs over Bluetooth.

A read type names one piece of vehicle data and knows how to fetch and decode
it from a Bluetooth vehicle. The router runs registered reads when the car
wakes and when asked to (for example by a coordinator's refresh interval), in
its per-car queue; see ``docs/bluetooth_vehicles.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class VehicleRead(Generic[T]):
    """One kind of data the router can read from a Bluetooth vehicle.

    ``read`` receives the router's primary vehicle and returns the decoded
    value, or ``None`` when the car answered without usable data. Transport
    and vehicle errors propagate; the router logs them and skips the callback.
    ``name`` identifies the read type, so it must be unique among the read
    types registered on one router.
    """

    name: str
    read: Callable[[Any], Awaitable[T | None]]


@dataclass(frozen=True)
class ChargeOnSolar:
    """The vehicle's Charge on Solar preference."""

    enabled: bool
    lower_charge_limit: float


def decode_charge_on_solar(reply: dict[str, Any]) -> ChargeOnSolar | None:
    """Decode a ``get_charge_on_solar()`` reply, or ``None`` if it carries no setting.

    A refused request (``result`` false), a reply without
    ``getChargeOnSolarFeatureResponse`` and one whose response has no
    ``charge_on_solar`` all decode to ``None``: none of them says what the
    setting is, and a default would read as "off".
    """
    response = reply.get("response")
    if not isinstance(response, dict):
        return None
    fields: dict[str, Any] = response  # pyright: ignore[reportUnknownVariableType]
    if fields.get("result") is not True:
        return None
    if "getChargeOnSolarFeatureResponse" not in fields:
        return None
    feature_response = fields["getChargeOnSolarFeatureResponse"]
    if not feature_response.HasField("charge_on_solar"):
        return None
    feature = feature_response.charge_on_solar
    return ChargeOnSolar(
        enabled=bool(feature.enabled),
        lower_charge_limit=float(feature.lower_charge_limit),
    )


async def _read_charge_on_solar(vehicle: Any) -> ChargeOnSolar | None:
    return decode_charge_on_solar(await vehicle.get_charge_on_solar())


CHARGE_ON_SOLAR: VehicleRead[ChargeOnSolar] = VehicleRead(
    "charge_on_solar", _read_charge_on_solar
)
"""The vehicle's Charge on Solar preference: enabled and lower charge limit."""
