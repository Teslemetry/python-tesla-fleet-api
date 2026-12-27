"""Tests for the Tesla OAuth authorization URL."""

from unittest import TestCase
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

from tesla_fleet_api.const import Scope
from tesla_fleet_api.tesla.oauth import TeslaFleetOAuth


class TestLoginUrl(TestCase):
    def test_query_parameters_round_trip(self) -> None:
        redirect_uri = "https://example.com/cb?flow=1&lang=en"
        state = "a+b&c"
        api = TeslaFleetOAuth(MagicMock(), "na", "id", redirect_uri=redirect_uri)

        url = api.get_login_url([Scope.OPENID, Scope.OFFLINE_ACCESS], state)

        self.assertEqual(
            parse_qs(urlsplit(url).query),
            {
                "response_type": ["code"],
                "client_id": ["id"],
                "redirect_uri": [redirect_uri],
                "scope": ["openid offline_access"],
                "state": [state],
            },
        )
