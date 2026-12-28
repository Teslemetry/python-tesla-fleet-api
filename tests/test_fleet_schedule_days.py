"""Fleet REST schedule day parameters."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class FleetScheduleDaysTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        parent = MagicMock()
        self.request = parent._request = AsyncMock()
        self.vehicle = VehicleFleet(parent, "VIN")

    async def test_charge_schedule_days(self) -> None:
        for days, expected in (
            (2, "Monday"),
            (65, "Sunday,Saturday"),
            ("62", "Monday,Tuesday,Wednesday,Thursday,Friday"),
            ("Thursday,Saturday", "Thursday,Saturday"),
            ("All", "All"),
        ):
            with self.subTest(days=days):
                await self.vehicle.add_charge_schedule(days, True, 0, 0, start_time=0)
                self.assertEqual(
                    self.request.await_args.kwargs["json"]["days_of_week"], expected
                )

    async def test_precondition_schedule_days(self) -> None:
        await self.vehicle.add_precondition_schedule(10, True, 0, 0, 480)
        self.assertEqual(
            self.request.await_args.kwargs["json"]["days_of_week"], "Monday,Wednesday"
        )

    async def test_invalid_masks_are_not_sent(self) -> None:
        for mask in (-1, 0, 128):
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                await self.vehicle.add_charge_schedule(mask, True, 0, 0, start_time=0)
        self.request.assert_not_awaited()
