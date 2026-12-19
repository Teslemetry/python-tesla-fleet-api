"""Unit tests for the Fleet API share invite endpoints."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.const import Method
from tesla_fleet_api.tesla.vehicle.fleet import VehicleFleet


class ShareInvitesRedeemTests(IsolatedAsyncioTestCase):
    """share_invites_redeem must send the code the way Tesla documents it."""

    async def test_redeem_sends_code_in_json_body(self) -> None:
        parent = MagicMock()
        request = AsyncMock(return_value={"response": {}})
        parent._request = request  # pyright: ignore[reportAttributeAccessIssue]
        vehicle = VehicleFleet(parent, "5YJXCAE43LF123456")

        await vehicle.share_invites_redeem("aqwl4JHU2q4aTeNROz8W9SpngoFvj")

        request.assert_awaited_once_with(
            Method.POST,
            "api/1/invitations/redeem",
            json={"code": "aqwl4JHU2q4aTeNROz8W9SpngoFvj"},
        )
