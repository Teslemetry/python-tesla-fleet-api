"""Fleet REST seat heater command parameters."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Level, Method, Seat
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class FleetSeatHeaterTests(IsolatedAsyncioTestCase):
    def test_legacy_rear_left_back_name(self) -> None:
        self.assertIs(Seat.REAT_LEFT_BACK, Seat.REAR_LEFT_BACK)
        self.assertEqual(Seat.REAR_LEFT_BACK, 3)

    async def test_front_left_sends_zero_based_seat_position(self) -> None:
        parent = MagicMock()
        parent._request = AsyncMock()
        vehicle = VehicleFleet(parent, "VIN")

        await vehicle.remote_seat_heater_request(Seat.FRONT_LEFT, Level.LOW)

        parent._request.assert_awaited_once_with(
            Method.POST,
            "api/1/vehicles/VIN/command/remote_seat_heater_request",
            json={"seat_position": 0, "level": 1},
        )
