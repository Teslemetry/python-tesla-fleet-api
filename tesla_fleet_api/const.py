"""Tesla Fleet API constants."""

import logging
from enum import Enum
from typing import Literal, TypeGuard

LOGGER = logging.getLogger(__package__)

Region = Literal["na", "eu", "cn"]

# BLE command-confirmation ladder depth: "optimistic" skips reply waits after a
# confirmed write, "ack" waits for an addressed ack or a matching state
# broadcast, "verify" additionally reads back state on an ack/broadcast timeout.
BluetoothConfirmation = Literal["optimistic", "ack", "verify"]

SERVERS: dict[Region, str] = {
    "na": "https://fleet-api.prd.na.vn.cloud.tesla.com",
    "eu": "https://fleet-api.prd.eu.vn.cloud.tesla.com",
    "cn": "https://fleet-api.prd.cn.vn.cloud.tesla.cn",
}

TOKEN_URLS: dict[Region, str] = {
    "na": "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token",
    "eu": "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token",
    "cn": "https://auth.tesla.cn/oauth2/v3/token",
}


def is_valid_region(value: str) -> TypeGuard[Region]:
    """Check if a string is a valid region and narrow its type."""
    return value in SERVERS


class IntEnum(int, Enum):
    """Integer Enum."""

    def __str__(self) -> str:
        return str(self.value)


class StrEnum(str, Enum):
    """String Enum."""

    def __str__(self) -> str:
        return self.value


class Method(StrEnum):
    """HTTP Methods."""

    GET = "GET"
    POST = "POST"
    DELETE = "DELETE"
    PATCH = "PATCH"


class Trunk(StrEnum):
    """Trunk options"""

    FRONT = "front"
    REAR = "rear"


class Seat(IntEnum):
    """Seat positions for heating, cooling and automatic climate.

    Values follow Fleet heater numbering. Pass the member itself to other
    commands so they can translate the position.
    """

    FRONT_LEFT = 0
    FRONT_RIGHT = 1
    REAR_LEFT = 2
    REAR_LEFT_BACK = 3
    REAT_LEFT_BACK = REAR_LEFT_BACK  # Legacy spelling.
    REAR_CENTER = 4
    REAR_RIGHT = 5
    REAR_RIGHT_BACK = 6
    THIRD_LEFT = 7
    THIRD_RIGHT = 8

    @property
    def cooling_position(self) -> int:
        """Return the Fleet cooling position for this seat."""
        try:
            return _COOLING_POSITIONS[self]
        except KeyError:
            raise ValueError(f"{self.name} does not support seat cooling") from None

    @property
    def auto_position(self) -> int:
        """Return the Fleet automatic climate position for this seat."""
        try:
            return _AUTO_POSITIONS[self]
        except KeyError:
            raise ValueError(
                f"{self.name} does not support automatic climate"
            ) from None


class AutoSeat(IntEnum):
    """Fleet automatic seat climate positions, 1-indexed."""

    FRONT_LEFT = 1
    FRONT_RIGHT = 2


_COOLING_POSITIONS = {
    Seat.FRONT_LEFT: 1,
    Seat.FRONT_RIGHT: 2,
    Seat.REAR_LEFT: 3,
    Seat.REAR_RIGHT: 4,
}

_AUTO_POSITIONS = {
    Seat.FRONT_LEFT: AutoSeat.FRONT_LEFT,
    Seat.FRONT_RIGHT: AutoSeat.FRONT_RIGHT,
}


class VehicleImageType(IntEnum):
    """Rendered vehicle image kinds available from ``vehicle_image_state()``.

    Values match the proto ``VehicleImageStateType`` enum (``APVIZ_*`` names).
    """

    AUTOPILOT_VISUALIZATION_WRAP = 1
    LICENSE_PLATE = 2


class Level(IntEnum):
    """Level options"""

    OFF = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3


class ClimateKeeperMode(IntEnum):
    """Climate Keeper Mode options"""

    OFF = 0
    KEEP_MODE = 1
    DOG_MODE = 2
    CAMP_MODE = 3


class CabinOverheatProtectionTemp(IntEnum):
    """COP Temp options"""

    LOW = 0  # 30C 90F
    MEDIUM = 1  # 35C 95F
    HIGH = 2  # 40C 100F


class VehicleDataEndpoint(StrEnum):
    """Endpoints options"""

    CHARGE_STATE = "charge_state"
    CLIMATE_STATE = "climate_state"
    CLOSURES_STATE = "closures_state"
    DRIVE_STATE = "drive_state"
    GUI_SETTINGS = "gui_settings"
    LOCATION_DATA = "location_data"
    CHARGE_SCHEDULE_DATA = "charge_schedule_data"
    PRECONDITIONING_SCHEDULE_DATA = "preconditioning_schedule_data"
    VEHICLE_CONFIG = "vehicle_config"
    VEHICLE_STATE = "vehicle_state"
    VEHICLE_DATA_COMBO = "vehicle_data_combo"


class NavigationOrder(StrEnum):
    """Where a destination goes in the current trip.

    Navigation methods take this, never a number: the Fleet API and the vehicle
    protocol number the same choices differently, so each transport converts.
    """

    REPLACE = "replace"
    PREPEND = "prepend"
    APPEND = "append"


class SunRoofCommand(StrEnum):
    """Sunroof options"""

    STOP = "stop"
    CLOSE = "close"
    VENT = "vent"


class WindowCommand(StrEnum):
    """Window Control options"""

    VENT = "vent"
    CLOSE = "close"


class DeviceType(StrEnum):
    """Device Type options"""

    ANDROID = "android"
    IOS_DEVELOPMENT = "ios-development"
    IOS_ENTERPRISE = "ios-enterprise"
    IOS_BETA = "ios-beta"
    IOS_PRODUCTION = "ios-production"


class Scope(StrEnum):
    """OAuth scopes: Tesla's own, then those only Teslemetry knows."""

    OPENID = "openid"
    EMAIL = "email"
    PROFILE = "profile"
    METADATA = "metadata"
    OFFLINE_ACCESS = "offline_access"
    USER_DATA = "user_data"
    VEHICLE_DEVICE_DATA = "vehicle_device_data"
    VEHICLE_LOCATION = "vehicle_location"
    VEHICLE_CMDS = "vehicle_cmds"
    VEHICLE_CHARGING_CMDS = "vehicle_charging_cmds"
    ENERGY_DEVICE_DATA = "energy_device_data"
    ENERGY_CMDS = "energy_cmds"

    # Teslemetry only: one family of the vehicle commands VEHICLE_CMDS covers.
    VEHICLE_CMDS_NAVIGATION = "vehicle_cmds:navigation"
    VEHICLE_CMDS_ALERTS = "vehicle_cmds:alerts"
    VEHICLE_CMDS_CLIMATE = "vehicle_cmds:climate"
    VEHICLE_CMDS_CHARGING = "vehicle_cmds:charging"
    VEHICLE_CMDS_MEDIA = "vehicle_cmds:media"
    VEHICLE_CMDS_LOCK = "vehicle_cmds:lock"
    VEHICLE_CMDS_ACCESS = "vehicle_cmds:access"
    VEHICLE_CMDS_SOFTWARE = "vehicle_cmds:software"
    VEHICLE_CMDS_SETTINGS = "vehicle_cmds:settings"

    # Teslemetry only: data and features Teslemetry keeps itself.
    ACTIVITY_READ = "activity_read"
    ACTIVITY_EDIT = "activity_edit"
    RECORDING_READ = "recording_read"
    AUTOMATION_READ = "automation_read"
    AUTOMATION_WRITE = "automation_write"


class EnergyOperationMode(StrEnum):
    """Energy Operation Mode options"""

    AUTONOMOUS = "autonomous"
    SELF_CONSUMPTION = "self_consumption"
    BACKUP = "backup"


class EnergyExportMode(StrEnum):
    """Energy Export Mode options"""

    BATTERY_OK = "battery_ok"
    PV_ONLY = "pv_only"
    NEVER = "never"


class TeslaEnergyPeriod(StrEnum):
    """Period for history for energy sites"""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"
    LIFETIME = "lifetime"


class WallConnectorThirdPartyVehicleMode(IntEnum):
    """Which vehicles a Wall Connector may charge (``WCThirdPartyVehicleMode``)."""

    ENABLED = 1  # any vehicle
    DISABLED = 2  # Tesla vehicles only
    DISABLED_NO_ROADSTER = 3
    VIN_ALLOW_LIST = 4
    COMPATIBILITY = 5


class EnergyIslandMode(IntEnum):
    """Island mode values for setIslandModeRequest.

    Discovered via mitmproxy capture of the Tesla mobile app and
    confirmed on PW2 (firmware 26.10.0) and PW3 (firmware 26.2.1).

    Mode 6 physically opens the grid contactor (off-grid) when sent
    with force=True. Mode 1 physically closes it (reconnect / on-grid).

    Note: mode=2 (previously assumed by the community to be off-grid)
    sets a preference but does NOT physically operate the contactor
    on either PW2 or PW3.
    """

    ON_GRID = 1
    OFF_GRID = 6


class EnergyDeviceIdentifierType(IntEnum):
    """Identifier type for energy device gRPC commands."""

    GATEWAY_DIN = 1
    SITE_UUID = 2
    SOLAR_INVERTER_DIN = 3
    WALL_CONNECTOR_DIN = 4


class AuthorizedClientKeyType(IntEnum):
    """Key type for energy gateway authorized clients.

    Sourced from the gateway's ``AUTHORIZED_KEY_TYPE_*`` protobuf enum;
    both RSA and ECC are live-verified to register and list back with the
    key type intact.
    """

    INVALID = 0
    RSA = 1
    ECC = 2


class AuthorizedClientType(IntEnum):
    """Client type used when registering an authorized client on an energy gateway.

    Sourced from Tesla's ``AuthorizedClientType`` protobuf enum (as
    reverse-engineered in pypowerwall's ``tedapi_combined.proto``).

    There is no WiFi-specific value: WiFi vs LAN refers to the transport,
    not the client type. pypowerwall's v1r flow registers its RSA key as
    ``CUSTOMER_MOBILE_APP``.
    """

    INVALID = 0
    CUSTOMER_MOBILE_APP = 1
    VEHICLE = 2


class AuthorizedClientState(IntEnum):
    """State of an authorized client registered on an energy gateway.

    BREAKING (as of the release introducing this docstring): the previous
    ``PENDING``/``PENDING_VERIFICATION`` names were mislabelled against the
    gateway's actual enum and are renamed here - ``PENDING`` is now
    ``PENDING_VERIFICATION`` and the old ``PENDING_VERIFICATION`` (value 2)
    is now ``PENDING_VERIFICATION_TIMEOUT``. Value 2 is a **terminal**
    failure state (the ~9-minute presence-proof window expired) - a
    register-then-poll pairing flow that treats it as still-in-progress
    hangs forever. ``INVALID``/``REMOVED`` were previously unmodeled.
    """

    INVALID = 0
    PENDING_VERIFICATION = 1
    PENDING_VERIFICATION_TIMEOUT = 2
    VERIFIED = 3
    REMOVED = 4


class AuthorizationRole(IntEnum):
    """Role granted to an authorized client on an energy gateway."""

    INVALID = 0
    CUSTOMER = 1
    VEHICLE = 2


class AuthorizedVerificationType(IntEnum):
    """How an authorized client's presence was verified on an energy gateway."""

    INVALID = 0
    PRESENCE_PROOF = 1
    BLE = 2
    SIGNED = 3
    HERMES_COMMAND = 4


class ClosureState(StrEnum):
    """Closure state options"""

    NONE = "none"
    MOVE = "move"
    STOP = "stop"
    OPEN = "open"
    CLOSE = "close"


class SeatHeaterLevel(StrEnum):
    """Seat heater level options"""

    OFF = "off"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TemperatureUnit(IntEnum):
    """Displayed temperature unit options"""

    FAHRENHEIT = 0
    CELSIUS = 1


class DistanceUnit(IntEnum):
    """Displayed distance unit options"""

    MILES = 0
    KILOMETERS = 1


class TimeDisplayFormat(IntEnum):
    """Displayed clock format options"""

    HOUR_12 = 0
    HOUR_24 = 1


class TirePressureUnit(IntEnum):
    """Displayed tire pressure unit options"""

    PSI = 0
    BAR = 1


class EnergyDisplayFormat(IntEnum):
    """Displayed energy/range unit options"""

    PERCENTAGE = 0
    DISTANCE = 1


class PhoneFontSize(IntEnum):
    """Paired-phone display font size options"""

    STANDARD = 0
    LARGE = 1


class BluetoothVehicleData(StrEnum):
    CHARGE_STATE = "GetChargeState"
    CLIMATE_STATE = "GetClimateState"
    DRIVE_STATE = "GetDriveState"
    LOCATION_STATE = "GetLocationState"
    CLOSURES_STATE = "GetClosuresState"
    CHARGE_SCHEDULE_STATE = "GetChargeScheduleState"
    PRECONDITIONING_SCHEDULE_STATE = "GetPreconditioningScheduleState"
    TIRE_PRESSURE_STATE = "GetTirePressureState"
    MEDIA_STATE = "GetMediaState"
    MEDIA_DETAIL_STATE = "GetMediaDetailState"
    SOFTWARE_UPDATE_STATE = "GetSoftwareUpdateState"
    PARENTAL_CONTROLS_STATE = "GetParentalControlsState"
    GUI_SETTINGS = "GetGuiSettings"
    PARKED_ACCESSORY_STATE = "GetParkedAccessoryState"
    LEGACY_VEHICLE_STATE = "GetLegacyVehicleState"
    ALERT_STATE = "GetAlertState"
    LIGHT_SHOW_STATE = "GetLightShowState"
    SUSPENSION_STATE = "GetSuspensionState"
    CHILD_PRESENCE_DETECTION_STATE = "GetChildPresenceDetectionState"
