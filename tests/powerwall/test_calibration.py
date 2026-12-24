"""Tests for the Powerwall calibration tracker.

The rules come from the approved three-state calibration design: states follow
the gateway's alert list, and "likely running" needs a sustained discharge above
home use while the alert is listed.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from tesla_fleet_api.tesla.powerwall import CalibrationState, CalibrationTracker

FIXTURE = Path(__file__).parent / "fixtures" / "powerwall_status.json"
STATUS: dict[str, Any] = json.loads(FIXTURE.read_text())

NOT_REQUESTED = CalibrationState.NOT_REQUESTED
REQUESTED = CalibrationState.REQUESTED
LIKELY_RUNNING = CalibrationState.LIKELY_RUNNING

# The alert lists Powerwall 3 owners have published, outside and during a calibration.
IDLE = ["SystemConnectedToGrid", "FWUpdateSucceeded"]
CALIBRATION = ["CalibrationRequested", *IDLE]
RUNNING_ALERT = ["BatteryCalibration", *IDLE]

HOME_W = 1630
EXPORTING_W = 8630
MISSING = object()


def reading(alerts: Any, battery: Any = -1250, load: Any = HOME_W) -> dict[str, Any]:
    """Return the captured status with its alerts and two meters replaced."""
    status = copy.deepcopy(STATUS)
    if alerts is not MISSING:
        status["control"]["alerts"] = {"active": alerts}
    values = {"BATTERY": battery, "LOAD": load}
    status["control"]["meterAggregates"] = [
        {**meter, "realPowerW": values.get(meter["location"], meter["realPowerW"])}
        for meter in status["control"]["meterAggregates"]
        if values.get(meter["location"]) is not MISSING
    ]
    return status


def discharge(tracker: CalibrationTracker, start: int, end: int) -> list[Any]:
    """Feed a 10-second-poll calibration discharge, both ends included."""
    return [
        tracker.update(reading(CALIBRATION, EXPORTING_W), now)
        for now in range(start, end + 1, 10)
    ]


def test_state_values_are_the_agreed_strings() -> None:
    """Home Assistant shows these strings as its sensor states."""
    assert [str(state) for state in CalibrationState] == [
        "not_requested",
        "requested",
        "likely_running",
    ]


@pytest.mark.parametrize("alerts", [[], IDLE])
def test_first_list_without_an_alert_is_not_requested(alerts: list[str]) -> None:
    assert CalibrationTracker().update(reading(alerts), 0) is NOT_REQUESTED


@pytest.mark.parametrize("alerts", [MISSING, None, {}, "CalibrationRequested"])
def test_no_alert_list_is_unknown(alerts: Any) -> None:
    assert CalibrationTracker().update(reading(alerts), 0) is None


@pytest.mark.parametrize(
    "status", [{}, {"control": None}, {"control": {"alerts": None}}]
)
def test_no_alert_section_is_unknown(status: dict[str, Any]) -> None:
    assert CalibrationTracker().update(status, 0) is None


@pytest.mark.parametrize(
    ("alerts", "listed"), [(CALIBRATION, REQUESTED), (RUNNING_ALERT, LIKELY_RUNNING)]
)
def test_alert_clears_after_two_consecutive_omissions(
    alerts: list[str], listed: CalibrationState
) -> None:
    tracker = CalibrationTracker()
    lists = [alerts, IDLE, alerts, IDLE, IDLE]
    states = [tracker.update(reading(a), i * 10) for i, a in enumerate(lists)]
    assert states == [listed, listed, listed, listed, NOT_REQUESTED]


def test_reading_without_a_list_keeps_the_omission_count() -> None:
    tracker = CalibrationTracker()
    lists = [CALIBRATION, IDLE, None, None, IDLE]
    states = [tracker.update(reading(a), i * 10) for i, a in enumerate(lists)]
    assert states == [REQUESTED, REQUESTED, None, None, NOT_REQUESTED]


def test_alerts_clear_separately() -> None:
    tracker = CalibrationTracker()
    lists = [[*RUNNING_ALERT, "CalibrationRequested"], CALIBRATION, RUNNING_ALERT]
    states = [tracker.update(reading(a), i * 10) for i, a in enumerate(lists)]
    assert states == [LIKELY_RUNNING] * 3
    assert tracker.update(reading(CALIBRATION), 30) is LIKELY_RUNNING
    assert tracker.update(reading(CALIBRATION), 40) is REQUESTED


def test_battery_calibration_needs_no_power() -> None:
    status = reading(RUNNING_ALERT, battery=MISSING, load=MISSING)
    assert CalibrationTracker().update(status, 0) is LIKELY_RUNNING


def test_discharge_becomes_likely_running_at_180_seconds() -> None:
    states = discharge(CalibrationTracker(), 0, 190)
    assert states == [REQUESTED] * 18 + [LIKELY_RUNNING] * 2


@pytest.mark.parametrize(
    ("excess", "state"), [(1000, LIKELY_RUNNING), (999, REQUESTED)]
)
def test_discharge_must_exceed_home_use_by_1000_watts(
    excess: int, state: CalibrationState
) -> None:
    tracker = CalibrationTracker()
    status = reading(CALIBRATION, HOME_W + excess)
    states = [tracker.update(status, now) for now in range(0, 181, 10)]
    assert states[-1] is state


def test_one_low_reading_restarts_the_180_seconds() -> None:
    tracker = CalibrationTracker()
    assert discharge(tracker, 0, 180)[-1] is LIKELY_RUNNING
    assert tracker.update(reading(CALIBRATION, HOME_W), 190) is REQUESTED
    assert discharge(tracker, 200, 380) == [REQUESTED] * 18 + [LIKELY_RUNNING]


def test_discharge_before_the_alert_does_not_count() -> None:
    tracker = CalibrationTracker()
    for now in range(0, 300, 10):
        assert tracker.update(reading(IDLE, EXPORTING_W), now) is NOT_REQUESTED
    assert discharge(tracker, 300, 480) == [REQUESTED] * 18 + [LIKELY_RUNNING]


def test_clearing_the_alert_restarts_the_180_seconds() -> None:
    tracker = CalibrationTracker()
    discharge(tracker, 0, 180)
    assert tracker.update(reading(IDLE, EXPORTING_W), 190) is LIKELY_RUNNING
    assert tracker.update(reading(IDLE, EXPORTING_W), 200) is NOT_REQUESTED
    assert tracker.update(reading(CALIBRATION, EXPORTING_W), 210) is REQUESTED


@pytest.mark.parametrize("value", [MISSING, None, "8630", True, float("nan")])
@pytest.mark.parametrize("meter", ["battery", "load"])
def test_unusable_power_neither_proves_nor_ends_the_discharge(
    meter: str, value: Any
) -> None:
    unusable = reading(CALIBRATION, **{"battery": EXPORTING_W, meter: value})
    tracker = CalibrationTracker()
    discharge(tracker, 0, 170)
    assert tracker.update(unusable, 180) is REQUESTED
    assert tracker.update(reading(CALIBRATION, EXPORTING_W), 190) is LIKELY_RUNNING
    assert tracker.update(unusable, 200) is LIKELY_RUNNING


def test_unusable_power_for_more_than_75_seconds_ends_likely_running() -> None:
    tracker = CalibrationTracker()
    discharge(tracker, 0, 180)
    unusable = reading(CALIBRATION, battery=None)
    assert tracker.update(unusable, 255) is LIKELY_RUNNING
    assert tracker.update(unusable, 256) is REQUESTED


def test_missed_polls_up_to_75_seconds_keep_the_discharge() -> None:
    tracker = CalibrationTracker()
    exporting = reading(CALIBRATION, EXPORTING_W)
    states = [tracker.update(exporting, now) for now in (0, 75, 150, 225, 300)]
    assert states == [REQUESTED] * 3 + [LIKELY_RUNNING] * 2


def test_missed_polls_over_75_seconds_restart_the_180_seconds() -> None:
    tracker = CalibrationTracker()
    discharge(tracker, 0, 180)
    assert discharge(tracker, 256, 436) == [REQUESTED] * 18 + [LIKELY_RUNNING]


def test_30_second_polling_tolerates_one_missed_read_but_not_two() -> None:
    """A failed read plus a slow reply puts just over 60 seconds between readings."""
    tracker = CalibrationTracker()
    exporting = reading(CALIBRATION, EXPORTING_W)
    times = (0, 30, 60, 90, 120, 150, 180, 242, 332)
    states = [tracker.update(exporting, now) for now in times]
    assert states == [REQUESTED] * 6 + [LIKELY_RUNNING] * 2 + [REQUESTED]


def test_reading_without_a_list_keeps_the_discharge() -> None:
    tracker = CalibrationTracker()
    discharge(tracker, 0, 170)
    assert tracker.update(reading(None, EXPORTING_W), 180) is None
    assert tracker.update(reading(CALIBRATION, EXPORTING_W), 190) is LIKELY_RUNNING


def test_time_defaults_to_the_monotonic_clock() -> None:
    tracker = CalibrationTracker()
    exporting = reading(CALIBRATION, EXPORTING_W)
    with patch(
        "tesla_fleet_api.tesla.powerwall.calibration.time.monotonic",
        side_effect=[5000.0, 5060.0, 5120.0, 5180.0],
    ):
        states = [tracker.update(exporting) for _ in range(4)]
    assert states == [REQUESTED] * 3 + [LIKELY_RUNNING]
