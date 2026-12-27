"""Automatic OAuth token refresh."""

import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import MagicMock

from tesla_fleet_api.tesla.oauth import TeslaFleetOAuth


class TestOAuthRefresh(IsolatedAsyncioTestCase):
    async def test_concurrent_callers_refresh_once(self) -> None:
        session = MagicMock()
        response = session.post.return_value.__aenter__.return_value
        response.ok = True

        async def token_response() -> dict[str, object]:
            # Let the other callers check the token while the refresh is pending.
            await asyncio.sleep(0)
            return {"access_token": "fresh", "refresh_token": "new", "expires_in": 60}

        response.json = token_response
        api = TeslaFleetOAuth(session, "na", "id", refresh_token="old")

        _, first, second = await asyncio.gather(
            api.check_access_token(), api.access_token(), api.access_token()
        )

        self.assertEqual((first, second), ("fresh", "fresh"))
        self.assertEqual(api.refresh_token, "new")
        session.post.assert_called_once()
