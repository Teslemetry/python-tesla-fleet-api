"""Typed ``find_authorized_clients()`` result for the local Powerwall.

:class:`AuthorizedClient` / :class:`AuthorizedClients` and the
``AuthorizedClientState`` / ``AuthorizationRole`` /
``AuthorizedVerificationType`` enums are the same objects the cloud
``TeslemetryEnergySite.find_authorized_clients()`` returns (defined in
``tesla_fleet_api.tesla.authorized_clients`` and ``tesla_fleet_api.const``),
so a caller treats a local and a cloud result identically. This module keeps
only the parser for the local ``{"clients": [...]}`` payload.
"""

from __future__ import annotations

from typing import Any, cast

from tesla_fleet_api.const import (
    AuthorizationRole,
    AuthorizedClientState,
    AuthorizedVerificationType,
)
from tesla_fleet_api.tesla.authorized_clients import (
    AuthorizedClient,
    AuthorizedClients,
    normalize_role,
    normalize_state,
    normalize_verification,
)


def _parse_client(entry: dict[str, Any]) -> AuthorizedClient:
    roles = entry.get("roles")
    return AuthorizedClient(
        public_key=entry.get("public_key"),
        state=normalize_state(entry.get("state")),
        roles=[normalize_role(role) for role in cast(list[Any], roles)]
        if isinstance(roles, list)
        else None,
        verification=normalize_verification(entry.get("verification")),
        raw=entry,
    )


def parse_authorized_clients(payload: dict[str, Any]) -> AuthorizedClients:
    """Parse a :meth:`PowerwallClient.list_authorized_clients` payload.

    ``payload`` is the unwrapped ``{"clients": [...], ...}`` shape (not the
    ``{"response": {...}}`` envelope).
    """
    entries = payload.get("clients", [])
    clients = [
        _parse_client(cast(dict[str, Any], entry))
        for entry in entries
        if isinstance(entry, dict)
    ]
    return AuthorizedClients(clients=clients, raw=payload)


__all__ = [
    "AuthorizationRole",
    "AuthorizedClient",
    "AuthorizedClientState",
    "AuthorizedClients",
    "AuthorizedVerificationType",
    "parse_authorized_clients",
]
