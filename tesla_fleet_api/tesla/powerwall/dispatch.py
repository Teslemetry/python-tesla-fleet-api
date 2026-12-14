"""Pick the route for Powerwall battery dispatch.

Gateway firmware 27.2.0 and later refuses local (LAN) battery dispatch
(``dispatch_battery_power``) with "operation 1770 not granted". On that
firmware, dispatch through the cloud still works while Remote Services are
enabled on the gateway.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final, cast

from tesla_fleet_api.const import StrEnum
from tesla_fleet_api.exceptions import InvalidResponse
from tesla_fleet_api.util import firmware_at_least

from .models import ControllerPayload, FirmwareDetails

LOCAL_DISPATCH_BLOCKED_FIRMWARE: Final = "27.2.0"
"""The first gateway firmware that refuses local battery dispatch."""

_FIRMWARE_VERSION: Final = re.compile(r"\d+(\.\d+)*")


class DispatchRoute(StrEnum):
    """Where to send a battery dispatch."""

    LOCAL = "local"
    CLOUD = "cloud"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class DispatchRouteDecision:
    """The chosen :class:`DispatchRoute` and a short reason to show the user."""

    route: DispatchRoute
    reason: str


@dataclass(frozen=True, slots=True)
class RemoteService:
    """The gateway's Remote Services grant, from ``system.supportMode.remoteService``.

    ``is_enabled`` is None when the gateway does not report it.
    ``expiry_time`` is the gateway's value as sent, or None when absent.
    """

    is_enabled: bool | None
    expiry_time: str | int | float | None


def _firmware_version(firmware: str | None) -> str | None:
    """Return the dotted version from a firmware string such as ``"27.2.0 ce38fd36"``."""
    if not isinstance(firmware, str):
        return None
    parts = firmware.split()
    if not parts or not _FIRMWARE_VERSION.fullmatch(parts[0]):
        return None
    return parts[0]


def select_dispatch_route(
    firmware: str | None,
    *,
    locally_paired: bool,
    remote_service_enabled: bool | None,
) -> DispatchRouteDecision:
    """Choose whether to dispatch the battery locally, through the cloud, or not at all.

    ``firmware`` is the gateway firmware version. A trailing git hash
    (``"27.2.0 ce38fd36"``) is ignored. ``locally_paired`` is True when the
    caller has a key paired with the gateway for local control.
    ``remote_service_enabled`` is the gateway's Remote Services state, or None
    when the caller cannot read it.

    - Firmware below 27.2.0: LOCAL when locally paired, else CLOUD.
    - Firmware 27.2.0 or later: CLOUD when Remote Services are enabled or
      unknown, else UNAVAILABLE. Unknown Remote Services picks CLOUD because
      the cloud reports the refusal itself, and a cloud-only caller has no
      way to read the state.
    - Unknown or unparseable firmware is treated as 27.2.0 or later, so it
      never picks LOCAL.

    CLOUD also needs the cloud key paired with the gateway; this does not
    check that.
    """
    version = _firmware_version(firmware)
    if version is not None and not firmware_at_least(
        version, LOCAL_DISPATCH_BLOCKED_FIRMWARE
    ):
        if locally_paired:
            return DispatchRouteDecision(
                DispatchRoute.LOCAL,
                f"Gateway firmware {version} allows local dispatch",
            )
        return DispatchRouteDecision(
            DispatchRoute.CLOUD,
            f"Gateway firmware {version} allows cloud dispatch; no local pairing",
        )

    if version is None:
        prefix = "Gateway firmware is unknown"
    else:
        prefix = f"Gateway firmware {version} blocks local dispatch"
    if remote_service_enabled is False:
        return DispatchRouteDecision(
            DispatchRoute.UNAVAILABLE,
            f"{prefix}; enable Remote Services on the Powerwall to dispatch through the cloud",
        )
    if remote_service_enabled is None:
        return DispatchRouteDecision(
            DispatchRoute.CLOUD,
            f"{prefix}; cloud dispatch needs Remote Services enabled, which could not be checked",
        )
    return DispatchRouteDecision(
        DispatchRoute.CLOUD,
        f"{prefix}; Remote Services are enabled, so dispatch goes through the cloud",
    )


def remote_service(controller: ControllerPayload) -> RemoteService:
    """Return the Remote Services grant from a :meth:`PowerwallClient.get_device_controller` payload.

    Raises :class:`InvalidResponse` when ``controller`` is not a mapping.
    """
    if not isinstance(controller, Mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise InvalidResponse(repr(controller))
    grant: Any = controller
    for key in ("system", "supportMode", "remoteService"):
        if not isinstance(grant, Mapping) or key not in grant:
            return RemoteService(is_enabled=None, expiry_time=None)
        grant = cast(Mapping[str, Any], grant)[key]
    if not isinstance(grant, Mapping):
        return RemoteService(is_enabled=None, expiry_time=None)
    body = cast(Mapping[str, Any], grant)
    is_enabled = body.get("isEnabled")
    expiry_time = body.get("expiryTime")
    return RemoteService(
        is_enabled=is_enabled if isinstance(is_enabled, bool) else None,
        expiry_time=(
            expiry_time
            if isinstance(expiry_time, (str, int, float))
            and not isinstance(expiry_time, bool)
            else None
        ),
    )


def gateway_firmware(details: FirmwareDetails) -> str | None:
    """Return the firmware version from a :meth:`PowerwallClient.get_firmware_details` payload.

    Returns None when the payload carries no version text.
    """
    version: Any = details
    for key in ("system", "version", "text"):
        if not isinstance(version, Mapping) or key not in version:
            return None
        version = cast(Mapping[str, Any], version)[key]
    return version if isinstance(version, str) and version else None


__all__ = [
    "LOCAL_DISPATCH_BLOCKED_FIRMWARE",
    "DispatchRoute",
    "DispatchRouteDecision",
    "RemoteService",
    "gateway_firmware",
    "remote_service",
    "select_dispatch_route",
]
