"""Decide a Powerwall's battery calibration state from its status readings."""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any, Final, TypeGuard, cast

from tesla_fleet_api.const import StrEnum

from .client import current_power
from .models import StatusPayload

CALIBRATION_DISCHARGE_WATTS: Final = 1000
"""How far battery output must exceed home use to look like a calibration."""

CALIBRATION_DISCHARGE_SECONDS: Final = 180
"""How long that discharge must last."""

CALIBRATION_MAX_GAP_SECONDS: Final = 75
"""The longest time between two discharge readings that still counts as one discharge.

With a reading every 30 seconds this allows one missed reading, late replies
included, and ends on two.
"""

CALIBRATION_CLEAR_READINGS: Final = 2
"""Consecutive alert lists that must omit an alert before it stops counting as listed."""

_REQUESTED_ALERT: Final = "CalibrationRequested"
_RUNNING_ALERT: Final = "BatteryCalibration"


class CalibrationState(StrEnum):
    """A Powerwall's battery calibration state, from :class:`CalibrationTracker`."""

    NOT_REQUESTED = "not_requested"
    REQUESTED = "requested"
    LIKELY_RUNNING = "likely_running"


class CalibrationTracker:
    """Follow one gateway's calibration state across its status readings.

    Create one tracker per gateway and call :meth:`update` once for each
    successful :meth:`PowerwallClient.get_status` reading, never for a failed
    one. The tracker sends nothing to the gateway.

    ``LIKELY_RUNNING`` is a guess. The gateway lists the same
    ``CalibrationRequested`` alert while a calibration is requested, postponed
    or running, and can keep it listed for days afterwards, so the tracker also
    looks for a battery discharge well above home use. Exporting from the
    battery for another reason while the alert is listed looks the same, and a
    site that cannot export may calibrate without being noticed. The refill and
    rest after the discharge report ``REQUESTED``.

    None of the states is an early warning: the alert can first appear as the
    discharge begins.
    """

    def __init__(self) -> None:
        self._omissions: dict[str, int] = {}
        self._discharge_start: float | None = None
        self._discharge_last: float | None = None

    def update(
        self, status: StatusPayload, now: float | None = None
    ) -> CalibrationState | None:
        """Take one status reading and return the calibration state.

        ``now`` is the reading's time in monotonic seconds, by default
        :func:`time.monotonic`. Returns None when the reading has no alert
        list; such a reading changes nothing the tracker remembers.
        """
        alerts = _active_alerts(status)
        if alerts is None:
            return None
        if now is None:
            now = time.monotonic()

        requested = self._is_listed(_REQUESTED_ALERT, alerts)
        running = self._is_listed(_RUNNING_ALERT, alerts)
        discharging = self._is_discharging(status, now) if requested else False
        if not requested:
            self._reset_discharge()

        if running or discharging:
            return CalibrationState.LIKELY_RUNNING
        if requested:
            return CalibrationState.REQUESTED
        return CalibrationState.NOT_REQUESTED

    def _is_listed(self, alert: str, alerts: list[Any]) -> bool:
        if alert in alerts:
            self._omissions[alert] = 0
            return True
        if alert not in self._omissions:
            return False
        self._omissions[alert] += 1
        if self._omissions[alert] < CALIBRATION_CLEAR_READINGS:
            return True
        del self._omissions[alert]
        return False

    def _is_discharging(self, status: StatusPayload, now: float) -> bool:
        if (
            self._discharge_last is not None
            and now - self._discharge_last > CALIBRATION_MAX_GAP_SECONDS
        ):
            self._reset_discharge()

        excess = _battery_excess_watts(status)
        if excess is not None:
            if excess < CALIBRATION_DISCHARGE_WATTS:
                self._reset_discharge()
            else:
                if self._discharge_start is None:
                    self._discharge_start = now
                self._discharge_last = now

        # Measured to the last qualifying reading, not to now, so a reading
        # without usable power cannot complete the discharge time.
        return (
            self._discharge_start is not None
            and self._discharge_last is not None
            and self._discharge_last - self._discharge_start
            >= CALIBRATION_DISCHARGE_SECONDS
        )

    def _reset_discharge(self) -> None:
        self._discharge_start = None
        self._discharge_last = None


def _active_alerts(status: StatusPayload) -> list[Any] | None:
    active: Any = status
    for key in ("control", "alerts", "active"):
        if not isinstance(active, Mapping) or key not in active:
            return None
        active = cast(Mapping[str, Any], active)[key]
    return cast(list[Any], active) if isinstance(active, list) else None


def _battery_excess_watts(status: StatusPayload) -> float | None:
    """Return battery output above home use, or None without usable power."""
    power: Mapping[str, Any] = current_power(status)
    battery = power.get("BATTERY")
    load = power.get("LOAD")
    if not _is_usable(battery) or not _is_usable(load):
        return None
    return battery - load


def _is_usable(watts: Any) -> TypeGuard[float]:
    return (
        isinstance(watts, (int, float))
        and not isinstance(watts, bool)
        and math.isfinite(watts)
    )


__all__ = [
    "CALIBRATION_CLEAR_READINGS",
    "CALIBRATION_DISCHARGE_SECONDS",
    "CALIBRATION_DISCHARGE_WATTS",
    "CALIBRATION_MAX_GAP_SECONDS",
    "CalibrationState",
    "CalibrationTracker",
]
