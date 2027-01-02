"""Tesla Fleet API"""

__author__ = "hello@teslemetry.com"
__version__ = "2.3.0"

from tesla_fleet_api.const import Region, is_valid_region
from tesla_fleet_api.funnel import (
    BleBroadcastPublisher,
    FieldPath,
    Observation,
    ObservationFunnel,
    ObservationSink,
    Publisher,
    TeslemetryStreamPublisher,
    VehicleDataResultPublisher,
)
from tesla_fleet_api.tariff import (
    TariffPeriod,
    TariffRate,
    TariffResolution,
    get_tariff_periods,
    unwrap_tariff_v2,
)
from tesla_fleet_api.tesla.bluetooth import TeslaBluetooth
from tesla_fleet_api.tesla.charging import (
    ChargingFee,
    ChargingInvoice,
    ChargingSession,
    parse_charging_history,
)
from tesla_fleet_api.tesla.fleet import TeslaFleetApi
from tesla_fleet_api.tesla.oauth import TeslaFleetOAuth
from tesla_fleet_api.tesla.vehicle.stream_glue import BleBroadcastStreamGlue, StreamSink
from tesla_fleet_api.teslemetry.scopes import missing_scopes
from tesla_fleet_api.teslemetry.teslemetry import (
    Teslemetry,
    TeslemetryClientRegistration,
    register_client,
)
from tesla_fleet_api.tessie.tessie import Tessie
from tesla_fleet_api.util import firmware_at_least, firmware_compare

__all__ = [
    "BleBroadcastPublisher",
    "BleBroadcastStreamGlue",
    "ChargingFee",
    "ChargingInvoice",
    "ChargingSession",
    "FieldPath",
    "Observation",
    "ObservationFunnel",
    "ObservationSink",
    "Publisher",
    "Region",
    "StreamSink",
    "TariffPeriod",
    "TariffRate",
    "TariffResolution",
    "TeslaFleetApi",
    "TeslaBluetooth",
    "TeslaFleetOAuth",
    "Teslemetry",
    "TeslemetryClientRegistration",
    "TeslemetryStreamPublisher",
    "Tessie",
    "VehicleDataResultPublisher",
    "firmware_at_least",
    "firmware_compare",
    "get_tariff_periods",
    "is_valid_region",
    "missing_scopes",
    "parse_charging_history",
    "register_client",
    "unwrap_tariff_v2",
]
