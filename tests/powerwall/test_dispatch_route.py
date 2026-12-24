"""Tests for the battery dispatch route selector and its input readers."""

from __future__ import annotations

from typing import Any

import pytest

from tesla_fleet_api.exceptions import InvalidResponse
from tesla_fleet_api.tesla.powerwall import (
    DispatchRoute,
    RemoteService,
    gateway_firmware,
    remote_service,
    select_dispatch_route,
)

LOCAL = DispatchRoute.LOCAL
CLOUD = DispatchRoute.CLOUD

# Suffixed versions are ones gateways report. hass-teslemetry issue 445: a paired
# Powerwall on "26.34.3-mp" had its dispatch sent to the cloud.
BELOW = [
    "27.1.9",
    "27.1",
    "26.26.4",
    "27.1.0 ce38fd36",
    "9.99.99",
    "26.34.3-mp 02dffdf7",
    "26.42.2-o-11-1",
    "24.12.6-PW3-AFCI",
]
AT_OR_ABOVE = [
    "27.2.0",
    "27.2",
    "27.2.0 ce38fd36",
    "27.2.1",
    "27.10.0",
    "28.0.0",
    "27.2.0-mp ce38fd36",
    "27.2.0-o-11-1",
]
UNKNOWN: list[Any] = [
    None,
    "",
    "   ",
    "Unknown",
    "27.x",
    "v27.1.0",
    "27..1",
    27.1,
    "mp-26.34.3",
    "26.34.3-",
    "26.34.3mp",
]


@pytest.mark.parametrize("firmware", BELOW)
@pytest.mark.parametrize("remote", [True, False, None])
def test_below_27_2_locally_paired_goes_local(
    firmware: str, remote: bool | None
) -> None:
    decision = select_dispatch_route(
        firmware, locally_paired=True, remote_service_enabled=remote
    )
    assert decision.route is LOCAL


@pytest.mark.parametrize("firmware", BELOW)
@pytest.mark.parametrize("remote", [True, False, None])
def test_below_27_2_not_paired_goes_cloud(firmware: str, remote: bool | None) -> None:
    decision = select_dispatch_route(
        firmware, locally_paired=False, remote_service_enabled=remote
    )
    assert decision.route is CLOUD


@pytest.mark.parametrize("firmware", AT_OR_ABOVE + UNKNOWN)
@pytest.mark.parametrize("paired", [True, False])
@pytest.mark.parametrize("remote", [True, False, None])
def test_27_2_and_later_or_unknown_goes_cloud(
    firmware: Any, paired: bool, remote: bool | None
) -> None:
    decision = select_dispatch_route(
        firmware, locally_paired=paired, remote_service_enabled=remote
    )
    assert decision.route is CLOUD


def test_reasons_name_the_firmware_and_cause() -> None:
    assert (
        "27.1.0 allows local"
        in select_dispatch_route(
            "27.1.0 ce38fd36", locally_paired=True, remote_service_enabled=None
        ).reason
    )
    assert (
        "no local pairing"
        in select_dispatch_route(
            "27.1.0", locally_paired=False, remote_service_enabled=None
        ).reason
    )
    assert (
        "firmware 27.2.0 blocks local"
        in select_dispatch_route(
            "27.2.0-mp ce38fd36", locally_paired=True, remote_service_enabled=None
        ).reason
    )
    assert (
        "Remote Services are off"
        in select_dispatch_route(
            "27.2.0", locally_paired=True, remote_service_enabled=False
        ).reason
    )
    assert (
        "could not be checked"
        in select_dispatch_route(
            "27.10", locally_paired=True, remote_service_enabled=None
        ).reason
    )
    assert (
        "firmware is unknown"
        in select_dispatch_route(
            None, locally_paired=True, remote_service_enabled=True
        ).reason
    )


def _controller(remote: Any) -> dict[str, Any]:
    return {"system": {"time": "t", "supportMode": {"remoteService": remote}}}


@pytest.mark.parametrize(
    ("controller", "expected"),
    [
        pytest.param(
            _controller(
                {
                    "isEnabled": True,
                    "expiryTime": "2026-12-20T00:00:00Z",
                    "sessionId": "s",
                }
            ),
            RemoteService(True, "2026-12-20T00:00:00Z"),
            id="enabled",
        ),
        pytest.param(
            _controller({"isEnabled": False, "expiryTime": 1797218632}),
            RemoteService(False, 1797218632),
            id="disabled_epoch_expiry",
        ),
        pytest.param(
            _controller({"isEnabled": "yes", "expiryTime": True}),
            RemoteService(None, None),
            id="wrong_types",
        ),
        pytest.param(_controller(None), RemoteService(None, None), id="null_grant"),
        pytest.param(
            {"system": {"supportMode": None}}, RemoteService(None, None), id="null_mode"
        ),
        pytest.param({"system": {}}, RemoteService(None, None), id="no_support_mode"),
        pytest.param({}, RemoteService(None, None), id="empty"),
    ],
)
def test_remote_service(controller: dict[str, Any], expected: RemoteService) -> None:
    assert remote_service(controller) == expected


@pytest.mark.parametrize("controller", [None, [], "x"])
def test_remote_service_unknown_shape(controller: Any) -> None:
    with pytest.raises(InvalidResponse):
        remote_service(controller)


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        (
            {"system": {"version": {"text": "27.2.0 ce38fd36", "githash": "x"}}},
            "27.2.0 ce38fd36",
        ),
        ({"system": {"version": {"text": ""}}}, None),
        ({"system": {"version": {}}}, None),
        ({"system": {}}, None),
        ({}, None),
    ],
)
def test_gateway_firmware(details: Any, expected: str | None) -> None:
    assert gateway_firmware(details) == expected
