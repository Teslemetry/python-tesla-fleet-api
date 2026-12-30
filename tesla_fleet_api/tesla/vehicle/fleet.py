from __future__ import annotations

import asyncio
from locale import getlocale
from time import time
from typing import TYPE_CHECKING, Any, Generic, List, TypeVar

from tesla_fleet_api.const import (
    AutoSeat,
    CabinOverheatProtectionTemp,
    ClimateKeeperMode,
    Level,
    Method,
    NavigationOrder,
    Seat,
    SunRoofCommand,
    Trunk,
    VehicleDataEndpoint,
    WindowCommand,
)
from tesla_fleet_api.exceptions import ReadOnlyError, VehicleOffline
from tesla_fleet_api.tesla.vehicle.vehicle import Vehicle

DEFAULT_LOCALE = (getlocale()[0] or "en-US").replace("_", "-")
# A cloud wake typically takes 10-30s to reach "online".
DEFAULT_WAKE_TIMEOUT = 60.0
# The Fleet API numbers these from 1, with 0 as unknown; the protobuf from 0.
_NAV_TRIP_ORDERS = {
    NavigationOrder.REPLACE: 1,
    NavigationOrder.PREPEND: 2,
    NavigationOrder.APPEND: 3,
}
# Tesla's REST command takes the names of ParentalControlsSetting_E, not its numbers.
_PARENTAL_CONTROLS_SETTINGS = {
    0: "SpeedLimit",
    1: "Acceleration",
    2: "SafetyFeatures",
    3: "Curfew",
    4: "BrowserBlocked",
    5: "TheaterBlocked",
    6: "ArcadeBlocked",
}

if TYPE_CHECKING:
    from tesla_fleet_api.tesla.fleet import TeslaFleetApi

FleetParentT = TypeVar("FleetParentT", bound="TeslaFleetApi")


def _schedule_days(days_of_week: str | int) -> str:
    """Convert a Sunday-first bitmask to the day names used by Fleet REST."""
    if isinstance(days_of_week, str) and not days_of_week.strip().isdigit():
        return days_of_week

    mask = int(days_of_week)
    if not 1 <= mask <= 127:
        raise ValueError(f"Invalid days of week: {days_of_week}")
    days = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
    return ",".join(day for i, day in enumerate(days) if mask & (1 << i))


class VehicleFleet(Vehicle[FleetParentT], Generic[FleetParentT]):
    """Class describing the Tesla Fleet API vehicle endpoints and commands."""

    def __init__(
        self, parent: FleetParentT, vin: str, *, read_only: bool = False
    ) -> None:
        super().__init__(parent, vin, read_only=read_only)
        self._request = parent._request  # pyright: ignore[reportPrivateUsage]
        if read_only:
            self._request = self._read_only_request

    async def _read_only_request(
        self, method: Method, path: str, *args: Any, **kwargs: Any
    ) -> dict[str, Any]:
        if method != Method.GET and not (
            method == Method.POST and self._is_read_only_post(path)
        ):
            raise ReadOnlyError()
        return await self.parent._request(method, path, *args, **kwargs)  # pyright: ignore[reportPrivateUsage]

    def _is_read_only_post(self, path: str) -> bool:
        """Fleet status posts a VIN list without changing the vehicles."""
        return path == "api/1/vehicles/fleet_status"

    async def actuate_trunk(self, which_trunk: Trunk | str) -> dict[str, Any]:
        """Controls the front or rear trunk."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/actuate_trunk",
            json={"which_trunk": which_trunk},
        )

    async def adjust_volume(self, volume: float) -> dict[str, Any]:
        """Adjusts vehicle media playback volume from 0.0 to 11.0."""
        if volume < 0.0 or volume > 11.0:
            raise ValueError("Volume must a number from 0.0 to 11.0")
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/adjust_volume",
            json={"volume": volume},
        )

    async def auto_conditioning_start(self) -> dict[str, Any]:
        """Starts climate preconditioning."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/auto_conditioning_start",
        )

    async def auto_conditioning_stop(self) -> dict[str, Any]:
        """Stops climate preconditioning."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/auto_conditioning_stop",
        )

    async def cancel_software_update(self) -> dict[str, Any]:
        """Cancels the countdown to install the vehicle software update."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/cancel_software_update",
        )

    async def charge_max_range(self) -> dict[str, Any]:
        """Charges in max range mode -- we recommend limiting the use of this mode to long trips."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/charge_max_range"
        )

    async def charge_port_door_close(self) -> dict[str, Any]:
        """Closes the charge port door."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/charge_port_door_close",
        )

    async def charge_port_door_open(self) -> dict[str, Any]:
        """Opens the charge port door."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/charge_port_door_open",
        )

    async def charge_standard(self) -> dict[str, Any]:
        """Charges in Standard mode."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/charge_standard"
        )

    async def charge_start(self) -> dict[str, Any]:
        """Starts charging the vehicle."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/charge_start"
        )

    async def charge_stop(self) -> dict[str, Any]:
        """Stops charging the vehicle."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/charge_stop"
        )

    async def clear_pin_to_drive_admin(self, pin: str | None = None):
        """Deactivates PIN to Drive and resets the associated PIN for vehicles running firmware versions 2023.44+. This command is only accessible to fleet managers or owners."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/clear_pin_to_drive_admin",
            json={"pin": pin},
        )

    async def door_lock(self) -> dict[str, Any]:
        """Locks the vehicle."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/door_lock"
        )

    async def door_unlock(self) -> dict[str, Any]:
        """Unlocks the vehicle."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/door_unlock"
        )

    async def erase_user_data(self) -> dict[str, Any]:
        """Erases user's data from the user interface. Requires the vehicle to be in park."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/erase_user_data"
        )

    async def flash_lights(self) -> dict[str, Any]:
        """Briefly flashes the vehicle headlights. Requires the vehicle to be in park."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/flash_lights"
        )

    async def guest_mode(self, enable: bool) -> dict[str, Any]:
        """Restricts certain vehicle UI functionality from guest users"""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/guest_mode",
            json={"enable": enable},
        )

    async def honk_horn(self) -> dict[str, Any]:
        """Honks the vehicle horn. Requires the vehicle to be in park."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/honk_horn"
        )

    async def media_next_fav(self) -> dict[str, Any]:
        """Advances media player to next favorite track."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_next_fav"
        )

    async def media_next_track(self) -> dict[str, Any]:
        """Advances media player to next track."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_next_track"
        )

    async def media_prev_fav(self) -> dict[str, Any]:
        """Advances media player to previous favorite track."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_prev_fav"
        )

    async def media_prev_track(self) -> dict[str, Any]:
        """Advances media player to previous track."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_prev_track"
        )

    async def media_toggle_playback(self) -> dict[str, Any]:
        """Toggles current play/pause state."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/media_toggle_playback",
        )

    async def media_volume_down(self) -> dict[str, Any]:
        """Turns the volume down by one."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_volume_down"
        )

    async def media_volume_up(self) -> dict[str, Any]:
        """Turns the volume up by one."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/media_volume_up"
        )

    async def navigation_gps_request(
        self, lat: float, lon: float, order: NavigationOrder = NavigationOrder.REPLACE
    ) -> dict[str, Any]:
        """Start navigation to coordinates.

        ``order`` replaces the current trip, or adds the destination as its next
        (``PREPEND``) or last (``APPEND``) stop.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/navigation_gps_request",
            json={
                "lat": lat,
                "lon": lon,
                "order": _NAV_TRIP_ORDERS[NavigationOrder(order)],
            },
        )

    async def navigation_request(
        self,
        value: str,
        type: str = "share_ext_content_raw",
        locale: str | None = None,
        timestamp_ms: int | None = None,
    ) -> dict[str, Any]:
        """Sends a location to the in-vehicle navigation system."""
        timestamp_ms = timestamp_ms or int(time() * 1000)
        locale = locale or DEFAULT_LOCALE
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/navigation_request",
            json={
                "value": {"android.intent.extra.TEXT": value},
                "type": type,
                "locale": locale,
                "timestamp_ms": timestamp_ms,
            },
        )

    async def navigation_sc_request(
        self, id: int, order: NavigationOrder = NavigationOrder.REPLACE
    ) -> dict[str, Any]:
        """Send a navigation request to a Tesla supercharger (and if applicable begin preconditioning).

        ``order`` replaces the current trip, or adds the destination as its next
        (``PREPEND``) or last (``APPEND``) stop.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/navigation_sc_request",
            json={"id": id, "order": _NAV_TRIP_ORDERS[NavigationOrder(order)]},
        )

    async def navigation_waypoints_request(self, waypoints: str) -> dict[str, Any]:
        """Sends a list of waypoints to the vehicle's navigation system."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/navigation_waypoints_request",
            json={"waypoints": waypoints},
        )

    async def parental_controls(self, activate: bool, pin: str) -> dict[str, Any]:
        """Activates or deactivates parental controls with a four-digit PIN."""
        command = (
            "parental_controls_activate" if activate else "parental_controls_deactivate"
        )
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/{command}",
            json={"pin": pin},
        )

    async def parental_controls_clear_pin_admin(self) -> dict[str, Any]:
        """Clears the parental controls PIN as admin (fleet manager/owner)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/parental_controls_clear_pin_admin",
        )

    async def parental_controls_enable_setting(
        self, setting: int, enable: bool
    ) -> dict[str, Any]:
        """Enables or disables a parental controls setting.

        ``setting`` is 0=speed_limit, 1=acceleration, 2=safety_features,
        3=curfew, 4=browser_blocked, 5=theater_blocked, 6=arcade_blocked.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/parental_controls_enable_setting",
            json={"setting": _PARENTAL_CONTROLS_SETTINGS[setting], "enable": enable},
        )

    async def parental_controls_set_speed_limit(
        self, limit_mph: float
    ) -> dict[str, Any]:
        """Sets the parental controls speed limit."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/parental_controls_set_speed_limit",
            json={"limit_mph": limit_mph},
        )

    async def remote_auto_seat_climate_request(
        self,
        auto_seat_position: Seat | AutoSeat | int,
        auto_climate_on: bool,
    ) -> dict[str, Any]:
        """Sets automatic seat heating and cooling.

        Pass a ``Seat`` member or a 1-indexed automatic climate position.
        The vehicle can reject remote comfort commands when
        ``climate_state().remote_heater_control_enabled`` is false.
        """
        if isinstance(auto_seat_position, Seat):
            auto_seat_position = auto_seat_position.auto_position
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_auto_seat_climate_request",
            json={
                "auto_seat_position": auto_seat_position,
                "auto_climate_on": auto_climate_on,
            },
        )

    async def remote_auto_steering_wheel_heat_climate_request(
        self, on: bool
    ) -> dict[str, Any]:
        """Sets automatic steering wheel heating on/off.

        The vehicle can reject remote comfort commands when
        ``climate_state().remote_heater_control_enabled`` is false.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_auto_steering_wheel_heat_climate_request",
            json={"on": on},
        )

    async def remote_boombox(self, sound: int) -> dict[str, Any]:
        """Plays a sound through the vehicle external speaker."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_boombox",
            json={"sound": sound},
        )

    async def remote_seat_cooler_request(
        self,
        seat_position: Seat | int,
        seat_cooler_level: Level | int,
    ) -> dict[str, Any]:
        """Sets seat cooling. Fleet REST documents only the two front seats."""
        if isinstance(seat_position, Seat):
            seat_position = seat_position.cooling_position
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_seat_cooler_request",
            json={
                "seat_position": seat_position,
                "seat_cooler_level": seat_cooler_level,
            },
        )

    async def remote_seat_heater_request(
        self,
        seat_position: Seat | int,
        seat_heater_level: Level | int,
    ) -> dict[str, Any]:
        """Sets seat heating.

        The vehicle can reject remote comfort commands when
        ``climate_state().remote_heater_control_enabled`` is false.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_seat_heater_request",
            json={
                "seat_position": seat_position,
                "level": seat_heater_level,
            },
        )

    async def remote_start_drive(self) -> dict[str, Any]:
        """Starts the vehicle remotely. Requires keyless driving to be enabled."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/remote_start_drive"
        )

    async def remote_steering_wheel_heat_level_request(
        self, level: Level | int
    ) -> dict[str, Any]:
        """Sets steering wheel heat level.

        The vehicle can reject remote comfort commands when
        ``climate_state().remote_heater_control_enabled`` is false.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_steering_wheel_heat_level_request",
            json={"level": level},
        )

    async def remote_steering_wheel_heater_request(self, on: bool) -> dict[str, Any]:
        """Sets steering wheel heating on/off.

        For vehicles that do not support auto steering wheel heat. The vehicle
        can reject remote comfort commands when
        ``climate_state().remote_heater_control_enabled`` is false.
        """
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remote_steering_wheel_heater_request",
            json={"on": on},
        )

    async def reset_pin_to_drive_pin(self) -> dict[str, Any]:
        """Removes PIN to Drive. Requires the car to be in Pin to Drive mode and not in Valet mode. Note that this only works if PIN to Drive is not active. This command also requires the Tesla Vehicle Command Protocol - for more information, please see refer to the documentation here."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/reset_pin_to_drive_pin",
        )

    async def reset_valet_pin(self) -> dict[str, Any]:
        """Removes PIN for Valet Mode."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/command/reset_valet_pin"
        )

    async def schedule_software_update(self, offset_sec: int) -> dict[str, Any]:
        """Schedules a vehicle software update (over the air "OTA") to be installed in the future."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/schedule_software_update",
            json={"offset_sec": offset_sec},
        )

    async def set_bioweapon_mode(
        self, on: bool, manual_override: bool
    ) -> dict[str, Any]:
        """Turns Bioweapon Defense Mode on and off."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_bioweapon_mode",
            json={"on": on, "manual_override": manual_override},
        )

    async def set_cabin_overheat_protection(
        self, on: bool, fan_only: bool
    ) -> dict[str, Any]:
        """Sets the vehicle overheat protection."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_cabin_overheat_protection",
            json={"on": on, "fan_only": fan_only},
        )

    async def set_charge_limit(self, percent: int) -> dict[str, Any]:
        """Sets the vehicle charge limit."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_charge_limit",
            json={"percent": percent},
        )

    async def set_charging_amps(self, charging_amps: int) -> dict[str, Any]:
        """Sets the vehicle charging amps."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_charging_amps",
            json={"charging_amps": charging_amps},
        )

    async def set_climate_keeper_mode(
        self, climate_keeper_mode: ClimateKeeperMode | int
    ) -> dict[str, Any]:
        """Enables climate keeper mode."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_climate_keeper_mode",
            json={"climate_keeper_mode": climate_keeper_mode},
        )

    async def set_cop_temp(
        self, cop_temp: CabinOverheatProtectionTemp | int
    ) -> dict[str, Any]:
        """Adjusts the Cabin Overheat Protection temperature (COP)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_cop_temp",
            json={"cop_temp": cop_temp},
        )

    async def set_pin_to_drive(self, on: bool, password: str | int) -> dict[str, Any]:
        """Sets a four-digit passcode for PIN to Drive. This PIN must then be entered before the vehicle can be driven."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_pin_to_drive",
            json={"on": on, "password": str(password)},
        )

    async def set_preconditioning_max(
        self, on: bool, manual_override: bool
    ) -> dict[str, Any]:
        """Sets an override for preconditioning — it should default to empty if no override is used."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_preconditioning_max",
            json={"on": on, "manual_override": manual_override},
        )

    async def set_scheduled_charging(self, enable: bool, time: int) -> dict[str, Any]:
        """Sets a time at which charging should be completed. The time parameter is minutes after midnight (e.g: time=120 schedules charging for 2:00am vehicle local time)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_scheduled_charging",
            json={"enable": enable, "time": time},
        )

    async def set_scheduled_departure(
        self,
        enable: bool = True,
        preconditioning_enabled: bool = False,
        preconditioning_weekdays_only: bool = False,
        departure_time: int = 0,
        off_peak_charging_enabled: bool = False,
        off_peak_charging_weekdays_only: bool = False,
        end_off_peak_time: int = 0,
    ) -> dict[str, Any]:
        """Sets a time at which departure should be completed. The time parameter is minutes after midnight (e.g: time=120 schedules departure for 2:00am vehicle local time)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_scheduled_departure",
            json={
                "enable": enable,
                "preconditioning_enabled": preconditioning_enabled,
                "preconditioning_weekdays_only": preconditioning_weekdays_only,
                "departure_time": departure_time,
                "off_peak_charging_enabled": off_peak_charging_enabled,
                "off_peak_charging_weekdays_only": off_peak_charging_weekdays_only,
                "end_off_peak_time": end_off_peak_time,
            },
        )

    async def set_sentry_mode(self, on: bool) -> dict[str, Any]:
        """Enables and disables Sentry Mode. Sentry Mode allows customers to watch the vehicle cameras live from the mobile app, as well as record sentry events."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_sentry_mode",
            json={"on": on},
        )

    async def set_temps(
        self,
        driver_temp: float,
        passenger_temp: float,
    ) -> dict[str, Any]:
        """Sets the driver and/or passenger-side cabin temperature (and other zones if sync is enabled)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_temps",
            json={"driver_temp": driver_temp, "passenger_temp": passenger_temp},
        )

    async def set_valet_mode(
        self, on: bool, password: str | int | None = None
    ) -> dict[str, Any]:
        """Turns on Valet Mode and sets a four-digit passcode that must then be entered to disable Valet Mode."""
        json_data: dict[str, Any] = {"on": on}
        if password is not None:
            json_data["password"] = str(password)
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_valet_mode",
            json=json_data,
        )

    async def set_vehicle_name(self, vehicle_name: str) -> dict[str, Any]:
        """Changes the name of a vehicle. This command also requires the Tesla Vehicle Command Protocol - for more information, please see refer to the documentation here."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/set_vehicle_name",
            json={"vehicle_name": vehicle_name},
        )

    async def speed_limit_activate(self, pin: str | int) -> dict[str, Any]:
        """Activates Speed Limit Mode with a four-digit PIN."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/speed_limit_activate",
            json={"pin": str(pin)},
        )

    async def speed_limit_clear_pin(self, pin: str | int) -> dict[str, Any]:
        """Deactivates Speed Limit Mode and resets the associated PIN."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/speed_limit_clear_pin",
            json={"pin": str(pin)},
        )

    async def speed_limit_clear_pin_admin(self) -> dict[str, Any]:
        """Deactivates Speed Limit Mode and resets the associated PIN for vehicles running firmware versions 2023.38+. This command is only accessible to fleet managers or owners."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/speed_limit_clear_pin_admin",
        )

    async def speed_limit_deactivate(self, pin: str | int) -> dict[str, Any]:
        """Deactivates Speed Limit Mode."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/speed_limit_deactivate",
            json={"pin": str(pin)},
        )

    async def speed_limit_set_limit(self, limit_mph: int) -> dict[str, Any]:
        """Sets the maximum speed allowed when Speed Limit Mode is active."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/speed_limit_set_limit",
            json={"limit_mph": limit_mph},
        )

    async def sun_roof_control(self, state: str | SunRoofCommand) -> dict[str, Any]:
        """Controls the panoramic sunroof on the Model S."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/sun_roof_control",
            json={"state": state},
        )

    async def take_drivenote(self, note: str) -> dict[str, Any]:
        """Records a drive note. The note parameter is truncated to 80 characters in length."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/take_drivenote",
            json={"note": note},
        )

    async def trigger_homelink(
        self,
        token: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        """Turns on HomeLink (used to open and close garage doors)."""
        data: dict[str, str | float] = {}
        if token:
            data["token"] = token
        # Guard on None, not truthiness: lat/lon of 0.0 are valid coordinates.
        if lat is not None and lon is not None:
            data["lat"] = lat
            data["lon"] = lon
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/trigger_homelink",
            json=data,
        )

    async def upcoming_calendar_entries(self, calendar_data: str) -> dict[str, Any]:
        """Upcoming calendar entries stored on the vehicle."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/upcoming_calendar_entries",
            json={"calendar_data": calendar_data},
        )

    async def window_control(
        self,
        command: str | WindowCommand,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        """Control the windows of a parked vehicle. Supported commands: vent and close. When closing, specify lat and lon of user to ensure they are within range of vehicle (unless this is an M3 platform vehicle)."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/window_control",
            json={"lat": lat, "lon": lon, "command": command},
        )

    async def drivers(
        self,
    ) -> dict[str, Any]:
        """Returns all allowed drivers for a vehicle. This endpoint is only available for the vehicle owner."""
        return await self._request(Method.GET, f"api/1/vehicles/{self.vin}/drivers")

    async def drivers_remove(
        self, share_user_id: str | int | None = None
    ) -> dict[str, Any]:
        """Removes driver access from a vehicle. Share users can only remove their own access. Owners can remove share access or their own."""
        return await self._request(
            Method.DELETE,
            f"api/1/vehicles/{self.vin}/drivers",
            {"share_user_id": share_user_id},
        )

    async def list(
        self, page: int | None = None, per_page: int | None = None
    ) -> dict[str, Any]:
        """Returns vehicles belonging to the account."""
        return await self._request(
            Method.GET, "api/1/vehicles", {"page": page, "per_page": per_page}
        )

    async def mobile_enabled(
        self,
    ) -> dict[str, Any]:
        """Returns whether or not mobile access is enabled for the vehicle."""
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/mobile_enabled"
        )

    async def nearby_charging_sites(
        self,
        count: int | None = None,
        radius: int | None = None,
        detail: bool | None = None,
    ) -> dict[str, Any]:
        """Returns the charging sites near the current location of the vehicle."""
        return await self._request(
            Method.GET,
            f"api/1/vehicles/{self.vin}/nearby_charging_sites",
            {"count": count, "radius": radius, "detail": detail},
        )

    async def options(self, vin: str) -> dict[str, Any]:
        """Returns vehicle option details."""
        return await self._request(
            Method.GET, "api/1/dx/vehicles/options", {"vin": vin}
        )

    async def recent_alerts(self) -> dict[str, Any]:
        """List of recent alerts"""
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/recent_alerts"
        )

    async def release_notes(
        self,
        staged: bool | None = None,
        language: int | None = None,
    ) -> dict[str, Any]:
        """Returns firmware release notes."""
        return await self._request(
            Method.GET,
            f"api/1/vehicles/{self.vin}/release_notes",
            {"staged": staged, "language": language},
        )

    async def service_data(self) -> dict[str, Any]:
        """Returns service data."""
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/service_data"
        )

    async def service_history(
        self,
        page: int | None = None,
        per_page: int | None = None,
    ) -> dict[str, Any]:
        """Returns one page of the vehicle's finished service visits, newest first.

        ``per_page`` is 1 to 50 and Tesla's default is 20. Read pages until
        ``pagination.next`` is null: ``pagination.count`` and
        ``pagination.pages`` are always null. De-duplicate by
        ``service_visit_id``, because a visit that completes during a read can
        show on two pages.

        Raises ``Forbidden`` (403) when Tesla has no ownership start date for the
        vehicle.

        Teslemetry serves this only on teslemetry.com's API, not on the
        teslemetry.pro business API. Tessie does not list this endpoint.
        """
        return await self._request(
            Method.GET,
            f"api/1/vehicles/{self.vin}/service_history",
            {"page": page, "per_page": per_page},
        )

    async def service_visit(self, service_visit_id: int) -> dict[str, Any]:
        """Returns one service visit with the work performed and its cost.

        ``service_visit_id`` comes from ``service_history``; any other raises
        ``NotFound`` (404). ``cost`` can be null and ``work_items`` empty, such as
        when the visit has no final invoice.

        Teslemetry serves this only on teslemetry.com's API, not on the
        teslemetry.pro business API. Tessie does not list this endpoint.
        """
        return await self._request(
            Method.GET,
            f"api/1/vehicles/{self.vin}/service_history/{service_visit_id}",
        )

    async def share_invites(self) -> dict[str, Any]:
        """Returns the share invites for a vehicle."""
        return await self._request(Method.GET, f"api/1/vehicles/{self.vin}/invitations")

    async def share_invites_create(self) -> dict[str, Any]:
        """Creates a share invite for a vehicle."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/invitations"
        )

    async def share_invites_redeem(self, code: str) -> dict[str, Any]:
        """Redeems a share invite."""
        return await self._request(
            Method.POST, "api/1/invitations/redeem", json={"code": code}
        )

    async def share_invites_revoke(self, id: str) -> dict[str, Any]:
        """Revokes a share invite."""
        return await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/invitations/{id}/revoke"
        )

    async def signed_command(self, routable_message: str) -> dict[str, Any]:
        """Signed Commands is a generic endpoint replacing legacy commands."""
        self._require_writable()
        return await self._send_signed_command(routable_message)

    async def _send_signed_command(self, routable_message: str) -> dict[str, Any]:
        """Send a checked command or an internally generated signed read."""
        request = self._request
        if self.read_only:
            # Only internally generated reads can bypass the POST guard.
            request = self.parent._request  # pyright: ignore[reportPrivateUsage]
        return await request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/signed_command",
            json={"routable_message": routable_message},
        )

    async def vehicle(
        self,
    ) -> dict[str, Any]:
        """Returns information about a vehicle."""
        return await self._request(Method.GET, f"api/1/vehicles/{self.vin}")

    async def vehicle_data(
        self,
        endpoints: list[VehicleDataEndpoint | str] | None = None,
    ) -> dict[str, Any]:
        """Makes a live call to the vehicle. This may return cached data if the vehicle is offline. For vehicles running firmware versions 2023.38+, location_data is required to fetch vehicle location. This will result in a location sharing icon to show on the vehicle UI."""
        endpoint_payload = ";".join(endpoints) if endpoints else None
        return await self._request(
            Method.GET,
            f"api/1/vehicles/{self.vin}/vehicle_data",
            {"endpoints": endpoint_payload},
        )

    async def vehicle_data_cached(self) -> dict[str, Any]:
        """Returns the last vehicle data the vehicle reported to Tesla, never waking it.

        The response has a subset of the ``vehicle_data`` keys in
        ``charge_state``, ``climate_state``, ``gui_settings`` and
        ``vehicle_state``, and never location or media. It can be hours old:
        check the ``timestamp`` of each block.

        Raises ``NotFound`` (404) when Tesla has no cached data for the vehicle,
        and ``PreconditionFailed`` (412) when the vehicle does not support it.

        Teslemetry serves this on both the teslemetry.com and teslemetry.pro
        APIs. Tessie does not list this endpoint.
        """
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/vehicle_data_cached"
        )

    # Polls the vehicle endpoint, not the wake endpoint, which is rate limited.
    _wake_poll_interval: float = 3

    async def wake_up(
        self, wait: bool = False, timeout: float = DEFAULT_WAKE_TIMEOUT
    ) -> dict[str, Any]:
        """Wakes the vehicle from sleep, which is a state to minimize idle energy consumption.

        The wake request returns before the vehicle is awake. With ``wait=True``
        this polls the Fleet vehicle endpoint until its state is ``"online"``
        and returns that response, raising ``VehicleOffline`` if it is not
        online within ``timeout`` seconds.
        """
        response = await self._request(
            Method.POST, f"api/1/vehicles/{self.vin}/wake_up"
        )
        if not wait:
            return response
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while response.get("response", {}).get("state") != "online":
            if loop.time() + self._wake_poll_interval > deadline:
                raise VehicleOffline()
            await asyncio.sleep(self._wake_poll_interval)
            # Tessie's vehicle() returns state at the top level instead.
            response = await VehicleFleet[FleetParentT].vehicle(self)
        return response

    async def warranty_details(self, vin: str | None) -> dict[str, Any]:
        """Returns warranty details."""
        return await self._request(
            Method.GET, "api/1/dx/warranty/details", {"vin": vin}
        )

    async def fleet_status(self, vins: List[str]) -> dict[str, Any]:
        """Checks whether vehicles can accept Tesla commands protocol for the partner's public key"""
        return await self._request(
            Method.POST, "api/1/vehicles/fleet_status", json={"vins": vins}
        )

    async def fleet_telemetry_config_create(
        self, config: dict[str, Any]
    ) -> dict[str, Any]:
        """Configures fleet telemetry."""
        return await self._request(
            Method.POST, "api/1/vehicles/fleet_telemetry_config", json=config
        )

    async def fleet_telemetry_config_jws(
        self, vins: List[str], token: str
    ) -> dict[str, Any]:
        """Configures fleet telemetry with a Tesla.SS256-signed JWS token.

        Build ``token`` with ``tesla_fleet_api.tesla.jws.sign_fleet_telemetry_config``
        using the partner's registered command key, or call
        ``VehicleSigned.fleet_telemetry_config_create`` to sign and send in one step.
        """
        return await self._request(
            Method.POST,
            "api/1/vehicles/fleet_telemetry_config_jws",
            json={"vins": vins, "token": token},
        )

    async def fleet_telemetry_config_get(self) -> dict[str, Any]:
        """Configures fleet telemetry."""
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/fleet_telemetry_config"
        )

    async def fleet_telemetry_config_delete(self) -> dict[str, Any]:
        """Configures fleet telemetry."""
        return await self._request(
            Method.DELETE, f"api/1/vehicles/{self.vin}/fleet_telemetry_config"
        )

    async def fleet_telemetry_errors(self) -> dict[str, Any]:
        """Returns recent fleet telemetry errors reported for this vehicle after receiving the config.

        Tesla lists the ``vehicle_device_data`` and ``vehicle_location`` scopes. It
        needs no partner token, unlike ``Partner.fleet_telemetry_errors``, which
        covers every vehicle on a partner's domain.
        """
        return await self._request(
            Method.GET, f"api/1/vehicles/{self.vin}/fleet_telemetry_errors"
        )

    async def add_charge_schedule(
        self,
        days_of_week: str | int,
        enabled: bool,
        lat: float,
        lon: float,
        start_time: int | None = None,
        end_time: int | None = None,
        one_time: bool | None = None,
        id: int | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Add a schedule for vehicle charging."""
        if start_time is None and end_time is None:
            raise ValueError("Either start_time or end_time or both must be provided")
        json_payload = {
            "days_of_week": _schedule_days(days_of_week),
            "enabled": enabled,
            "end_enabled": end_time is not None,
            "lat": lat,
            "lon": lon,
            "start_enabled": start_time is not None,
        }
        if start_time is not None:
            json_payload["start_time"] = start_time
        if end_time is not None:
            json_payload["end_time"] = end_time
        if id is not None:
            json_payload["id"] = id
        if one_time is not None:
            json_payload["one_time"] = one_time
        if name is not None:
            json_payload["name"] = name

        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/add_charge_schedule",
            json=json_payload,
        )

    async def add_precondition_schedule(
        self,
        days_of_week: str | int,
        enabled: bool,
        lat: float,
        lon: float,
        precondition_time: int,
        id: int | None = None,
        one_time: bool | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Add or modify a preconditioning schedule."""
        json_payload = {
            "days_of_week": _schedule_days(days_of_week),
            "enabled": enabled,
            "lat": lat,
            "lon": lon,
            "precondition_time": precondition_time,
        }
        if id is not None:
            json_payload["id"] = id
        if one_time is not None:
            json_payload["one_time"] = one_time
        if name is not None:
            json_payload["name"] = name

        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/add_precondition_schedule",
            json=json_payload,
        )

    async def remove_charge_schedule(self, id: int) -> dict[str, Any]:
        """Removes the scheduled charging settings."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remove_charge_schedule",
            json={"id": id},
        )

    async def remove_precondition_schedule(self, id: int) -> dict[str, Any]:
        """Removes the scheduled precondition settings."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/remove_precondition_schedule",
            json={"id": id},
        )

    async def batch_remove_charge_schedules(
        self, home: bool, work: bool, other: bool
    ) -> dict[str, Any]:
        """Batch removes charge schedules by location type."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/batch_remove_charge_schedules",
            json={"home": home, "work": work, "other": other},
        )

    async def batch_remove_precondition_schedules(
        self, home: bool, work: bool, other: bool
    ) -> dict[str, Any]:
        """Batch removes precondition schedules by location type."""
        return await self._request(
            Method.POST,
            f"api/1/vehicles/{self.vin}/command/batch_remove_precondition_schedules",
            json={"home": home, "work": work, "other": other},
        )
