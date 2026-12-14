"""Unit tests for the typed `find_authorized_clients()` result shape.

Exercises the local parsing (`parse_authorized_clients` and its per-field
normalizers) directly, and checks that the result types are the same objects
the cloud `TeslemetryEnergySite.find_authorized_clients()` returns.
"""

from __future__ import annotations

from tesla_fleet_api.tesla.powerwall.authorized_clients import (
    AuthorizationRole,
    AuthorizedClient,
    AuthorizedClients,
    AuthorizedClientState,
    AuthorizedVerificationType,
    parse_authorized_clients,
)


def test_parse_authorized_clients_types_known_fields() -> None:
    payload = {
        "clients": [
            {
                "public_key": "AQID",
                "state": "VERIFIED",
                "roles": ["CUSTOMER"],
                "verification": "SIGNED",
                "type": "CUSTOMER_MOBILE_APP",
                "identifier": "abc-123",
            }
        ],
        "enable_line_switch_off": True,
    }
    result = parse_authorized_clients(payload)
    assert isinstance(result, AuthorizedClients)
    assert len(result.clients) == 1
    client = result.clients[0]
    assert client.public_key == "AQID"
    assert client.state is AuthorizedClientState.VERIFIED
    assert client.roles == [AuthorizationRole.CUSTOMER]
    assert client.verification is AuthorizedVerificationType.SIGNED
    assert client.raw == payload["clients"][0]
    assert result.raw is payload


def test_parse_authorized_clients_empty_list() -> None:
    result = parse_authorized_clients({"clients": []})
    assert result.clients == []


def test_unknown_state_int_is_returned_unchanged() -> None:
    """A state number the enum doesn't know must never raise or become None."""
    result = parse_authorized_clients({"clients": [{"public_key": "AQID", "state": 99}]})
    assert result.clients[0].state == 99


def test_unknown_state_name_is_returned_unchanged() -> None:
    result = parse_authorized_clients(
        {"clients": [{"public_key": "AQID", "state": "SOME_FUTURE_STATE"}]}
    )
    assert result.clients[0].state == "SOME_FUTURE_STATE"


def test_missing_optional_fields_become_none() -> None:
    result = parse_authorized_clients({"clients": [{"public_key": None}]})
    client = result.clients[0]
    assert client.state is None
    assert client.roles is None
    assert client.verification is None


def test_non_dict_entries_are_skipped() -> None:
    result = parse_authorized_clients({"clients": [{"public_key": "AQID"}, "garbage", None]})
    assert len(result.clients) == 1


def test_types_are_shared_with_the_cloud_result() -> None:
    """A local and a cloud result use the same types, not look-alike copies."""
    from tesla_fleet_api import const
    from tesla_fleet_api.teslemetry import energysite

    assert AuthorizedClientState is const.AuthorizedClientState
    assert AuthorizationRole is const.AuthorizationRole
    assert AuthorizedVerificationType is const.AuthorizedVerificationType
    assert AuthorizedClient is energysite.AuthorizedClient
    assert AuthorizedClients is energysite.AuthorizedClients


def test_powerwall_package_exports_the_shared_types() -> None:
    from tesla_fleet_api.tesla import powerwall

    assert powerwall.AuthorizedClients is AuthorizedClients
    assert powerwall.AuthorizedClientState is AuthorizedClientState
