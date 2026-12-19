"""Routing wrappers with per-command failover across backends."""

from tesla_fleet_api.router.base import (
    FAILOVER_SAFE_ERRORS,
    ResultHandler,
    HealthCheck,
    Router,
    is_failover_safe,
)
from tesla_fleet_api.router.vehicle import VehicleRouter
from tesla_fleet_api.tesla.vehicle.reads import (
    CHARGE_ON_SOLAR,
    ChargeOnSolar,
    VehicleRead,
)
from tesla_fleet_api.router.energysite import (
    EnergySiteRouter,
    LOCAL_LIVE_STATUS_KEYS,
    LOCAL_SITE_INFO_KEYS,
    merge_local_into_cloud,
    merge_live_status,
    merge_site_info,
)

__all__ = [
    "Router",
    "VehicleRouter",
    "VehicleRead",
    "ChargeOnSolar",
    "CHARGE_ON_SOLAR",
    "EnergySiteRouter",
    "HealthCheck",
    "ResultHandler",
    "FAILOVER_SAFE_ERRORS",
    "is_failover_safe",
    "LOCAL_LIVE_STATUS_KEYS",
    "LOCAL_SITE_INFO_KEYS",
    "merge_local_into_cloud",
    "merge_live_status",
    "merge_site_info",
]
