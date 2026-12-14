"""Typed authorized-client entries shared by the cloud and local energy sites.

``TeslemetryEnergySite.find_authorized_clients()`` and the local
``PowerwallEnergySite.find_authorized_clients()`` both return
:class:`AuthorizedClients`, so a caller treats either result the same way.
Each keeps its own parser for its own envelope; this module holds only the
result types and the per-field normalizers.

Tesla has not published an OpenAPI schema for the authorized-clients
endpoint, so the ``AuthorizedClientState``/``AuthorizationRole``/
``AuthorizedVerificationType`` enums in ``const.py`` are the schema of record.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tesla_fleet_api.const import (
    AuthorizationRole,
    AuthorizedClientState,
    AuthorizedVerificationType,
)


def normalize_state(value: Any) -> AuthorizedClientState | int | str | None:
    """Type a raw ``state`` value against ``AuthorizedClientState``.

    A recognized int or member name (case-insensitive) becomes the enum
    member. A present but unrecognized value, such as a state number from
    newer gateway firmware, is returned unchanged rather than dropped to
    ``None``: only a genuinely absent field means ``None``. ``bool`` is
    excluded from the int branch since it subclasses ``int`` but is never a
    legal state code.
    """
    if value is None or isinstance(value, (AuthorizedClientState, bool)):
        return value
    if isinstance(value, int):
        try:
            return AuthorizedClientState(value)
        except ValueError:
            return value
    if isinstance(value, str):
        try:
            return AuthorizedClientState[value.strip().upper()]
        except KeyError:
            return value
    return value


def normalize_role(value: Any) -> AuthorizationRole | int | str | None:
    """Type a raw role value against ``AuthorizationRole``, as :func:`normalize_state`."""
    if value is None or isinstance(value, (AuthorizationRole, bool)):
        return value
    if isinstance(value, int):
        try:
            return AuthorizationRole(value)
        except ValueError:
            return value
    if isinstance(value, str):
        try:
            return AuthorizationRole[value.strip().upper()]
        except KeyError:
            return value
    return value


def normalize_verification(
    value: Any,
) -> AuthorizedVerificationType | int | str | None:
    """Type a raw ``verification`` value, as :func:`normalize_state`."""
    if value is None or isinstance(value, (AuthorizedVerificationType, bool)):
        return value
    if isinstance(value, int):
        try:
            return AuthorizedVerificationType(value)
        except ValueError:
            return value
    if isinstance(value, str):
        try:
            return AuthorizedVerificationType[value.strip().upper()]
        except KeyError:
            return value
    return value


@dataclass(frozen=True, slots=True)
class AuthorizedClient:
    """One client entry registered on an energy gateway.

    ``public_key``, ``state``, ``roles``, and ``verification`` are modeled.
    Tesla has not published this response's schema, so anything else on an
    entry (``type``, ``key_type``, ``added_time``, ``identifier``,
    ``authorized_by_public_key``) is available via ``raw`` rather than
    guessed at.
    """

    public_key: str | None
    state: AuthorizedClientState | int | str | None
    roles: list[AuthorizationRole | int | str | None] | None
    verification: AuthorizedVerificationType | int | str | None
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class AuthorizedClients:
    """Parsed result of a ``find_authorized_clients()`` call.

    ``clients`` holds the typed entries and ``raw`` the payload they were
    parsed from. How a malformed payload is handled is up to the parser:
    see ``tesla_fleet_api.teslemetry.energysite.parse_authorized_clients``
    and ``tesla_fleet_api.tesla.powerwall.authorized_clients.parse_authorized_clients``.
    """

    clients: list[AuthorizedClient]
    raw: Any


__all__ = [
    "AuthorizedClient",
    "AuthorizedClients",
    "normalize_role",
    "normalize_state",
    "normalize_verification",
]
