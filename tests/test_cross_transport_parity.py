"""Cross-transport parity: the same Python call must build semantically
equivalent vehicle instructions over the Fleet REST (cloud) path and the BLE
signed-command (protobuf) path.

Response bodies legitimately differ in FORM (cloud returns a REST JSON dict,
BLE returns decoded protobuf), so these tests assert on the *outbound
instruction* each transport constructs from identical arguments - that is where
a parameter-handling divergence between the two code paths would show up.

The cloud path is exercised through ``VehicleFleet`` with ``_request`` mocked;
the BLE path through ``VehicleBluetooth`` with ``_send`` mocked (see
``ble_mocked_transport``).
"""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import (
    AutoSeat,
    Level,
    Method,
    NavigationOrder,
    Seat,
)
from tesla_fleet_api.tesla.vehicle.bluetooth import VehicleBluetooth
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet
from tesla_protocol.command.car_server_pb2 import (
    Action,
    HvacSeatCoolerActions,
    ParentalControlsEnableSettingsAction,
    RemoteNavTripOrder_E,
    VehicleAction,
)
from tesla_protocol.command.universal_message_pb2 import RoutableMessage

from ble_mocked_transport import (
    MockedBleTransportTestCase,
    decrypt_sent_command,
    infotainment_action_ok_reply,
)

# The Fleet API's number and the protobuf value for each order.
TRIP_ORDERS = {
    NavigationOrder.REPLACE: (1, RemoteNavTripOrder_E.RemoteNavTripOrderReplace),
    NavigationOrder.PREPEND: (2, RemoteNavTripOrder_E.RemoteNavTripOrderPrepend),
    NavigationOrder.APPEND: (3, RemoteNavTripOrder_E.RemoteNavTripOrderAppend),
}


def _make_fleet_vehicle(vin: str) -> tuple[VehicleFleet[Any], AsyncMock]:
    """A ``VehicleFleet`` whose ``_request`` is mocked to capture the REST call."""
    parent = MagicMock()
    request = AsyncMock(return_value={"response": {"result": True}})
    parent._request = request  # pyright: ignore[reportAttributeAccessIssue]
    return VehicleFleet(parent, vin), request


def _sent_vehicle_action(
    vehicle: VehicleBluetooth[Any], send: AsyncMock
) -> VehicleAction:
    """Decrypt the signed command the BLE transport was about to send."""
    assert send.await_args is not None
    sent_msg = cast("RoutableMessage", send.await_args.args[0])
    plaintext = decrypt_sent_command(vehicle, sent_msg)
    return Action.FromString(plaintext).vehicleAction


class SeatClimateParityTests(MockedBleTransportTestCase):
    async def test_cooling_positions(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()

        for member, position in (
            (Seat.FRONT_LEFT, 1),
            (Seat.FRONT_RIGHT, 2),
            (Seat.REAR_LEFT, 3),
            (Seat.REAR_RIGHT, 4),
        ):
            for seat in (member, position):
                for level, proto_level in (
                    (Level.OFF, HvacSeatCoolerActions.HvacSeatCoolerLevel_Off),
                    (Level.LOW, HvacSeatCoolerActions.HvacSeatCoolerLevel_Low),
                    (Level.MEDIUM, HvacSeatCoolerActions.HvacSeatCoolerLevel_Med),
                    (Level.HIGH, HvacSeatCoolerActions.HvacSeatCoolerLevel_High),
                ):
                    with self.subTest(seat=repr(seat), level=level):
                        await cloud.remote_seat_cooler_request(seat, level)
                        self.assertEqual(
                            request.await_args.kwargs["json"],
                            {"seat_position": position, "seat_cooler_level": level},
                        )
                        await ble.remote_seat_cooler_request(seat, level)
                        action = _sent_vehicle_action(ble, send)
                        command = action.hvacSeatCoolerActions.hvacSeatCoolerAction[0]
                        self.assertEqual(command.seat_position, position)
                        self.assertEqual(command.seat_cooler_level, proto_level)

    async def test_auto_positions(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()

        for auto, position in ((AutoSeat.FRONT_LEFT, 1), (AutoSeat.FRONT_RIGHT, 2)):
            for seat in (Seat[auto.name], auto, position):
                with self.subTest(seat=repr(seat)):
                    await cloud.remote_auto_seat_climate_request(seat, True)
                    payload = request.await_args.kwargs["json"]
                    self.assertEqual(payload["auto_seat_position"], position)
                    await ble.remote_auto_seat_climate_request(seat, True)
                    action = _sent_vehicle_action(ble, send)
                    command = action.autoSeatClimateAction.carseat[0]
                    self.assertEqual(command.seat_position, position)

    async def test_unsupported_positions_are_rejected_before_sending(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        ble, send = self.make_vehicle()
        front = (Seat.FRONT_LEFT, Seat.FRONT_RIGHT)
        cooled = (*front, Seat.REAR_LEFT, Seat.REAR_RIGHT)
        for vehicle in (cloud, ble):
            for seat in Seat:
                with self.subTest(seat=seat.name, vehicle=type(vehicle).__name__):
                    if seat not in cooled:
                        with self.assertRaisesRegex(ValueError, seat.name):
                            await vehicle.remote_seat_cooler_request(seat, Level.HIGH)
                    if seat not in front:
                        with self.assertRaisesRegex(ValueError, seat.name):
                            await vehicle.remote_auto_seat_climate_request(seat, True)
        request.assert_not_awaited()
        send.assert_not_awaited()


class TriggerHomelinkParityTests(MockedBleTransportTestCase):
    """``trigger_homelink`` must carry the given coordinates on both transports.

    Regression: the cloud path used a truthy ``if lat and lon`` check that
    silently dropped a valid ``0.0`` coordinate, while BLE (``is not None``)
    kept it - a genuine parameter-handling divergence.
    """

    async def test_zero_coordinates_survive_on_both_transports(self) -> None:
        # Cloud (REST)
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.trigger_homelink(token="tok", lat=0.0, lon=0.0)
        assert request.await_args is not None
        cloud_json = request.await_args.kwargs["json"]
        self.assertEqual(cloud_json["lat"], 0.0)
        self.assertEqual(cloud_json["lon"], 0.0)
        self.assertEqual(cloud_json["token"], "tok")

        # BLE (signed protobuf)
        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.trigger_homelink(token="tok", lat=0.0, lon=0.0)
        action = _sent_vehicle_action(ble, send).vehicleControlTriggerHomelinkAction
        self.assertEqual(action.location.latitude, 0.0)
        self.assertEqual(action.location.longitude, 0.0)
        self.assertEqual(action.token, "tok")

    async def test_omitted_coordinates_absent_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.trigger_homelink(token="tok")
        assert request.await_args is not None
        cloud_json = request.await_args.kwargs["json"]
        self.assertNotIn("lat", cloud_json)
        self.assertNotIn("lon", cloud_json)

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.trigger_homelink(token="tok")
        action = _sent_vehicle_action(ble, send).vehicleControlTriggerHomelinkAction
        # No location submessage set when coordinates are omitted.
        self.assertFalse(action.HasField("location"))


class AdjustVolumeParityTests(MockedBleTransportTestCase):
    """``adjust_volume`` must reject the same out-of-range values on both
    transports.

    Regression: the cloud path validated ``0.0 <= volume <= 11.0`` and raised
    ``ValueError``; the BLE path forwarded any float to the car unchecked - a
    parameter-validation divergence.
    """

    async def test_out_of_range_rejected_on_both_transports(self) -> None:
        for bad in (-1.0, 11.5):
            cloud, request = _make_fleet_vehicle(self.VIN)
            with self.assertRaises(ValueError):
                await cloud.adjust_volume(bad)
            request.assert_not_awaited()

            ble, send = self.make_vehicle()
            with self.assertRaises(ValueError):
                await ble.adjust_volume(bad)
            send.assert_not_awaited()

    async def test_in_range_sends_absolute_volume_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.adjust_volume(5.0)
        assert request.await_args is not None
        self.assertEqual(request.await_args.kwargs["json"], {"volume": 5.0})

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.adjust_volume(5.0)
        action = _sent_vehicle_action(ble, send)
        self.assertAlmostEqual(action.mediaUpdateVolume.volume_absolute_float, 5.0)


class ClearPinToDriveAdminParityTests(MockedBleTransportTestCase):
    """``clear_pin_to_drive_admin`` targets the same feature (PIN-to-Drive
    admin reset) on both transports, though the wire forms now legitimately
    differ - a documented, accepted gap, not a bug:

    Fix (live-verified, see report history / task tfa-ble-pin-clear-verify):
    BLE previously built ``DrivingClearSpeedLimitPinAction`` (the
    Speed-Limit-Mode pin clear) instead of a PIN-to-Drive action at all -
    confirmed by the vehicle rejecting a live call with reason
    ``speed_limit_mode_active``. BLE now builds
    ``VehicleControlResetPinToDriveAdminAction``, which has no pin field, so
    ``pin`` is accepted (cross-transport signature parity) but not sent.
    Cloud's REST endpoint still takes ``pin`` in the body - that divergence
    is real but expected.
    """

    async def test_cloud_still_sends_pin_ble_ignores_it(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.clear_pin_to_drive_admin(pin="1234")
        assert request.await_args is not None
        self.assertEqual(request.await_args.kwargs["json"], {"pin": "1234"})

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.clear_pin_to_drive_admin(pin="1234")
        action = _sent_vehicle_action(ble, send)
        self.assertEqual(
            action.WhichOneof("vehicle_action_msg"),
            "vehicleControlResetPinToDriveAdminAction",
        )
        self.assertFalse(action.HasField("drivingClearSpeedLimitPinAction"))


class NavigationOrderParityTests(MockedBleTransportTestCase):
    """The navigation methods must give one ``NavigationOrder`` the same meaning
    on both transports, and take no numbers.

    Regressions: BLE sent the Fleet API's number as the protobuf value, so 1
    replaced the trip by cloud but added a stop by BLE; an omitted ``order`` went
    to the cloud as ``null``; and BLE's ``navigation_sc_request`` took no ``id``.
    """

    async def _send_both(
        self, method: str, *args: Any
    ) -> tuple[dict[str, Any], VehicleAction]:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await getattr(cloud, method)(*args)
        assert request.await_args is not None

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await getattr(ble, method)(*args)
        return request.await_args.kwargs["json"], _sent_vehicle_action(ble, send)

    async def test_gps_order_means_the_same_on_both_transports(self) -> None:
        for order, (number, trip_order) in TRIP_ORDERS.items():
            with self.subTest(order=order):
                body, action = await self._send_both(
                    "navigation_gps_request", 37.3230, -122.0322, order
                )
                self.assertEqual(
                    body, {"lat": 37.3230, "lon": -122.0322, "order": number}
                )
                self.assertEqual(action.navigationGpsRequest.order, trip_order)

    async def test_sc_id_and_order_mean_the_same_on_both_transports(self) -> None:
        for order, (number, trip_order) in TRIP_ORDERS.items():
            with self.subTest(order=order):
                body, action = await self._send_both("navigation_sc_request", 42, order)
                self.assertEqual(body, {"id": 42, "order": number})
                request = action.navigationSuperchargerRequest
                self.assertEqual(request.id, 42)
                self.assertEqual(request.remote_nav_trip_order, trip_order)

    async def test_omitted_order_replaces_the_trip_on_both_transports(self) -> None:
        number, trip_order = TRIP_ORDERS[NavigationOrder.REPLACE]
        body, action = await self._send_both(
            "navigation_gps_request", 37.3230, -122.0322
        )
        self.assertEqual(body["order"], number)
        self.assertEqual(action.navigationGpsRequest.order, trip_order)

        body, action = await self._send_both("navigation_sc_request", 42)
        self.assertEqual(body["order"], number)
        self.assertEqual(
            action.navigationSuperchargerRequest.remote_nav_trip_order, trip_order
        )

    async def test_numbers_are_refused_on_both_transports(self) -> None:
        for method, args in (
            ("navigation_gps_request", (37.3230, -122.0322)),
            ("navigation_sc_request", (42,)),
        ):
            for number in (0, 1, 2, 3):
                with self.subTest(method=method, number=number):
                    cloud, request = _make_fleet_vehicle(self.VIN)
                    with self.assertRaises(ValueError):
                        await getattr(cloud, method)(*args, number)
                    request.assert_not_awaited()

                    ble, send = self.make_vehicle()
                    send.return_value = infotainment_action_ok_reply()
                    with self.assertRaises(ValueError):
                        await getattr(ble, method)(*args, number)
                    send.assert_not_awaited()


class UpcomingCalendarEntriesParityTests(MockedBleTransportTestCase):
    """``upcoming_calendar_entries`` must carry the same ``calendar_data`` string
    on both the REST-only cloud path and its new signed-command BLE sibling."""

    async def test_calendar_data_survives_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.upcoming_calendar_entries("some-ics-payload")
        assert request.await_args is not None
        self.assertEqual(
            request.await_args.kwargs["json"], {"calendar_data": "some-ics-payload"}
        )

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.upcoming_calendar_entries("some-ics-payload")
        action = _sent_vehicle_action(ble, send)
        self.assertEqual(
            action.uiSetUpcomingCalendarEntries.calendar_data, "some-ics-payload"
        )


class TakeDrivenoteParityTests(MockedBleTransportTestCase):
    """``take_drivenote`` must carry the same ``note`` string on both the
    REST-only cloud path and its new signed-command BLE sibling."""

    async def test_note_survives_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.take_drivenote("brake noise up front")
        assert request.await_args is not None
        self.assertEqual(
            request.await_args.kwargs["json"], {"note": "brake noise up front"}
        )

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.take_drivenote("brake noise up front")
        action = _sent_vehicle_action(ble, send)
        self.assertEqual(action.takeDrivenoteAction.note, "brake noise up front")


class NavigationWaypointsRequestParityTests(MockedBleTransportTestCase):
    """``navigation_waypoints_request`` must carry the same ``waypoints``
    string on both the new REST cloud path and its existing signed-command
    BLE sibling."""

    async def test_waypoints_survive_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.navigation_waypoints_request("some-waypoints-payload")
        assert request.await_args is not None
        self.assertEqual(
            request.await_args.kwargs["json"],
            {"waypoints": "some-waypoints-payload"},
        )

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.navigation_waypoints_request("some-waypoints-payload")
        action = _sent_vehicle_action(ble, send)
        self.assertEqual(
            action.navigationWaypointsRequest.waypoints, "some-waypoints-payload"
        )


class AddChargeScheduleParityTests(MockedBleTransportTestCase):
    """``add_charge_schedule`` must accept a midnight ``start_time`` of ``0``
    on both transports.

    Regression: both used a truthy ``not start_time`` check, so a schedule
    starting at 00:00 with no end time was rejected as missing both times.
    """

    async def test_midnight_start_sent_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.add_charge_schedule(
            days_of_week="monday", enabled=True, lat=0.0, lon=0.0, start_time=0
        )
        assert request.await_args is not None
        cloud_json = request.await_args.kwargs["json"]
        self.assertEqual(cloud_json["start_time"], 0)
        self.assertTrue(cloud_json["start_enabled"])

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.add_charge_schedule(
            days_of_week="monday", enabled=True, lat=0.0, lon=0.0, start_time=0
        )
        schedule = _sent_vehicle_action(ble, send).addChargeScheduleAction
        self.assertEqual(schedule.days_of_week, 2)
        self.assertEqual(schedule.start_time, 0)
        self.assertTrue(schedule.start_enabled)


class ScheduleNameParityTests(MockedBleTransportTestCase):
    """A schedule's ``name`` must be sent on both transports."""

    async def test_charge_schedule_name_sent_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.add_charge_schedule(
            "monday", True, -27.5, 153.0, start_time=60, name="Off peak"
        )
        assert request.await_args is not None
        self.assertEqual(request.await_args.kwargs["json"]["name"], "Off peak")

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.add_charge_schedule(
            "monday", True, -27.5, 153.0, start_time=60, name="Off peak"
        )
        schedule = _sent_vehicle_action(ble, send).addChargeScheduleAction
        self.assertEqual(schedule.name, "Off peak")

    async def test_precondition_schedule_name_sent_on_both_transports(self) -> None:
        cloud, request = _make_fleet_vehicle(self.VIN)
        await cloud.add_precondition_schedule(
            "monday", True, -27.5, 153.0, precondition_time=450, name="Commute"
        )
        assert request.await_args is not None
        self.assertEqual(request.await_args.kwargs["json"]["name"], "Commute")

        ble, send = self.make_vehicle()
        send.return_value = infotainment_action_ok_reply()
        await ble.add_precondition_schedule(
            "monday", True, -27.5, 153.0, precondition_time=450, name="Commute"
        )
        schedule = _sent_vehicle_action(ble, send).addPreconditionScheduleAction
        self.assertEqual(schedule.name, "Commute")


class ParentalControlsSettingParityTests(MockedBleTransportTestCase):
    """One setting number means the same setting on both transports.

    Intent: Tesla's REST command takes the protobuf enum's names, while the
    signed command takes its numbers.
    """

    async def test_every_setting_means_the_same_on_both_transports(self) -> None:
        for (
            name,
            number,
        ) in ParentalControlsEnableSettingsAction.ParentalControlsSetting_E.items():
            with self.subTest(setting=name):
                cloud, request = _make_fleet_vehicle(self.VIN)
                await cloud.parental_controls_enable_setting(number, False)
                request.assert_awaited_once_with(
                    Method.POST,
                    f"api/1/vehicles/{self.VIN}/command/parental_controls_enable_setting",
                    json={"setting": name, "enable": False},
                )

                ble, send = self.make_vehicle()
                send.return_value = infotainment_action_ok_reply()
                await ble.parental_controls_enable_setting(number, False)
                action = _sent_vehicle_action(
                    ble, send
                ).parentalControlsEnableSettingsAction
                self.assertEqual(action.setting, number)
                self.assertFalse(action.enable)
