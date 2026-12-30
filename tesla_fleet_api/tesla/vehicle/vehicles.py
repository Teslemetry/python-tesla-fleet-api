from __future__ import annotations
from typing import TYPE_CHECKING, Any, Generic, Literal, TypeVar

from bleak.backends.device import BLEDevice
from cryptography.hazmat.primitives.asymmetric import ec

from tesla_fleet_api.const import BluetoothConfirmation
from tesla_fleet_api.tesla.vehicle.signed import VehicleSigned
from tesla_fleet_api.tesla.vehicle.bluetooth import (
    DEFAULT_KEEPALIVE_INTERVAL,
    VehicleBluetooth,
)
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet
from tesla_fleet_api.tesla.vehicle.vehicle import Vehicle

if TYPE_CHECKING:
    from tesla_fleet_api.tesla.fleet import TeslaFleetApi
    from tesla_fleet_api.tesla.bluetooth import TeslaBluetooth

FleetParentT = TypeVar("FleetParentT", bound="TeslaFleetApi")
BluetoothClientT = TypeVar("BluetoothClientT", bound="TeslaBluetooth")


class Vehicles(dict[str, Vehicle[Any]], Generic[FleetParentT]):
    """Class containing and creating vehicles."""

    _parent: FleetParentT
    Fleet: type[VehicleFleet[FleetParentT]] = VehicleFleet
    Signed: type[VehicleSigned[FleetParentT]] = VehicleSigned
    Bluetooth: type[VehicleBluetooth[FleetParentT]] = VehicleBluetooth

    def __init__(self, parent: FleetParentT) -> None:
        self._parent = parent

    def createFleet(
        self, vin: str, *, read_only: bool = False
    ) -> VehicleFleet[FleetParentT]:
        """Creates a Fleet API vehicle."""
        vehicle = self.Fleet(self._parent, vin, read_only=read_only)
        self[vin] = vehicle
        return vehicle

    def createSigned(
        self, vin: str, *, read_only: bool = False
    ) -> VehicleSigned[FleetParentT]:
        """Creates a Fleet API vehicle that uses command protocol."""
        vehicle = self.Signed(self._parent, vin, read_only=read_only)
        self[vin] = vehicle
        return vehicle

    def createBluetooth(
        self,
        vin: str,
        confirmation: BluetoothConfirmation | bool = "ack",
        keepalive_interval: float | None = DEFAULT_KEEPALIVE_INTERVAL,
        optimistic: bool | None = None,
        raise_unconfirmed: bool = False,
        *,
        verify_commands: bool | None = None,
        key: ec.EllipticCurvePrivateKey | Literal[False] | None = None,
        wake_if_asleep: bool = True,
        read_only: bool = False,
    ) -> VehicleBluetooth[FleetParentT]:
        """Creates a bluetooth vehicle that uses command protocol.

        ``confirmation`` sets the confirmation ladder depth: ``"optimistic"``
        skips reply waits after a confirmed write, ``"ack"`` (default) waits
        for an addressed ack or a matching state broadcast, ``"verify"``
        additionally reads back state on an ack/broadcast timeout.
        ``keepalive_interval`` seconds of GATT idleness triggers a passive read
        to hold the link open (``None``/``0`` disables).
        ``raise_unconfirmed=True`` raises ``BluetoothUnconfirmedCommand``
        instead of resolving a still-inconclusive ladder as a best-effort
        success. ``verify_commands``/``optimistic`` are deprecated aliases for
        ``confirmation="verify"``/``confirmation="optimistic"``. See
        ``VehicleBluetooth``'s docstring for the full ladder.
        ``key=False`` explicitly disables signing, for a passive listener;
        ``key=None`` (the default) keeps the usual parent-key fallback.
        ``wake_if_asleep=False`` stops a sleeping vehicle being woken over BLE
        to run an infotainment command (it raises instead).
        """
        vehicle = self.Bluetooth(
            self._parent,
            vin,
            key,
            confirmation=confirmation,
            keepalive_interval=keepalive_interval,
            optimistic=optimistic,
            raise_unconfirmed=raise_unconfirmed,
            verify_commands=verify_commands,
            wake_if_asleep=wake_if_asleep,
            read_only=read_only,
        )
        self[vin] = vehicle
        return vehicle

    def specific(
        self, vin: str, *, read_only: bool = False
    ) -> VehicleFleet[FleetParentT]:
        """Legacy method for creating a Fleet API vehicle."""
        return self.createFleet(vin, read_only=read_only)

    def specificSigned(
        self, vin: str, *, read_only: bool = False
    ) -> VehicleSigned[FleetParentT]:
        """Legacy method for creating a Fleet API vehicle that uses command protocol."""
        return self.createSigned(vin, read_only=read_only)


class VehiclesBluetooth(dict[str, Vehicle[Any]], Generic[BluetoothClientT]):
    """Class containing and creating bluetooth vehicles."""

    _parent: BluetoothClientT
    Bluetooth: type[VehicleBluetooth[BluetoothClientT]] = VehicleBluetooth

    def __init__(self, parent: BluetoothClientT) -> None:
        self._parent = parent

    def create(
        self,
        vin: str,
        key: ec.EllipticCurvePrivateKey | Literal[False] | None = None,
        device: BLEDevice | None = None,
        confirmation: BluetoothConfirmation | bool = "ack",
        keepalive_interval: float | None = DEFAULT_KEEPALIVE_INTERVAL,
        optimistic: bool | None = None,
        raise_unconfirmed: bool = False,
        *,
        verify_commands: bool | None = None,
        wake_if_asleep: bool = True,
        read_only: bool = False,
    ) -> VehicleBluetooth[BluetoothClientT]:
        """Creates a bluetooth vehicle that uses command protocol.

        ``confirmation`` sets the confirmation ladder depth: ``"optimistic"``
        skips reply waits after a confirmed write, ``"ack"`` (default) waits
        for an addressed ack or a matching state broadcast, ``"verify"``
        additionally reads back state on an ack/broadcast timeout.
        ``keepalive_interval`` seconds of GATT idleness triggers a passive read
        to hold the link open (``None``/``0`` disables).
        ``raise_unconfirmed=True`` raises ``BluetoothUnconfirmedCommand``
        instead of resolving a still-inconclusive ladder as a best-effort
        success. ``verify_commands``/``optimistic`` are deprecated aliases for
        ``confirmation="verify"``/``confirmation="optimistic"``. See
        ``VehicleBluetooth``'s docstring for the full ladder.
        ``key=False`` explicitly disables signing, for a passive listener;
        ``key=None`` (the default) keeps the usual parent-key fallback.
        ``wake_if_asleep=False`` stops a sleeping vehicle being woken over BLE
        to run an infotainment command (it raises instead).
        """
        return self.createBluetooth(
            vin,
            key,
            device,
            confirmation,
            keepalive_interval,
            optimistic,
            raise_unconfirmed,
            verify_commands=verify_commands,
            wake_if_asleep=wake_if_asleep,
            read_only=read_only,
        )

    def createBluetooth(
        self,
        vin: str,
        key: ec.EllipticCurvePrivateKey | Literal[False] | None = None,
        device: BLEDevice | None = None,
        confirmation: BluetoothConfirmation | bool = "ack",
        keepalive_interval: float | None = DEFAULT_KEEPALIVE_INTERVAL,
        optimistic: bool | None = None,
        raise_unconfirmed: bool = False,
        *,
        verify_commands: bool | None = None,
        wake_if_asleep: bool = True,
        read_only: bool = False,
    ) -> VehicleBluetooth[BluetoothClientT]:
        """Creates a bluetooth vehicle that uses command protocol.

        ``confirmation`` sets the confirmation ladder depth: ``"optimistic"``
        skips reply waits after a confirmed write, ``"ack"`` (default) waits
        for an addressed ack or a matching state broadcast, ``"verify"``
        additionally reads back state on an ack/broadcast timeout.
        ``keepalive_interval`` seconds of GATT idleness triggers a passive read
        to hold the link open (``None``/``0`` disables).
        ``raise_unconfirmed=True`` raises ``BluetoothUnconfirmedCommand``
        instead of resolving a still-inconclusive ladder as a best-effort
        success. ``verify_commands``/``optimistic`` are deprecated aliases for
        ``confirmation="verify"``/``confirmation="optimistic"``. See
        ``VehicleBluetooth``'s docstring for the full ladder.
        ``key=False`` explicitly disables signing, for a passive listener;
        ``key=None`` (the default) keeps the usual parent-key fallback.
        ``wake_if_asleep=False`` stops a sleeping vehicle being woken over BLE
        to run an infotainment command (it raises instead).
        """
        vehicle = self.Bluetooth(
            self._parent,
            vin,
            key,
            device,
            confirmation=confirmation,
            keepalive_interval=keepalive_interval,
            optimistic=optimistic,
            raise_unconfirmed=raise_unconfirmed,
            verify_commands=verify_commands,
            wake_if_asleep=wake_if_asleep,
            read_only=read_only,
        )
        self[vin] = vehicle
        return vehicle
