"""Tests for TeslemetryEnergySite.find_gateway_address(), the typed accessor
over the Teslemetry ``command/networking_status`` endpoint.

Only ``eth``/``wifi`` are considered (never ``gsm`` - cellular isn't a LAN
path), in ``eth``, ``wifi`` order: an address inside a caller-supplied
network wins, then one outside 192.168.90.0/24, the Powerwall's internal
network, then any. A caller network wider than 192.168.90.0/24 does not count
as containing an internal address. Address
fields on the wire have been observed as both raw big-endian uint32 integers
and dotted-quad strings - see ``GatewayAddressRealCaptureTests`` and
``GatewayAddressStringFormatTests`` for the real captured samples this
decoding is pinned against (see ``_decode_ipv4``/``_parse_gateway_address`` in
``tesla_fleet_api/teslemetry/energysite.py``).

A null body or an unrecognized response shape is malformed data and must
raise :class:`~tesla_fleet_api.exceptions.InvalidResponse`; a well-formed
response that simply has no usable interface returns ``None``.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from ipaddress import IPv4Address, IPv4Network
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from tesla_fleet_api.exceptions import InvalidResponse
from tesla_fleet_api.teslemetry import POWERWALL_INTERNAL_NETWORK
from tesla_fleet_api.teslemetry.teslemetry import Teslemetry

_UNSET = object()


def _fake_response(*, json_body: object = _UNSET) -> MagicMock:
    resp = MagicMock()
    resp.status = 200
    resp.ok = True
    resp.content_type = "application/json"
    resp.url = "https://example.com/x"
    resp.headers = {}
    resp.json = AsyncMock(return_value={} if json_body is _UNSET else json_body)
    resp.text = AsyncMock(return_value="")
    return resp


def _make_session(response: object) -> MagicMock:
    session = MagicMock()

    @asynccontextmanager
    async def _ctx(*args: Any, **kwargs: Any):
        yield response

    session.request = MagicMock(side_effect=lambda *a, **k: _ctx(*a, **k))
    return session


def _make_site(json_body: object):
    api = Teslemetry(
        session=_make_session(_fake_response(json_body=json_body)),
        access_token="token",
    )
    return api.energySites.create(12345)


class GatewayAddressRealCaptureTests(IsolatedAsyncioTestCase):
    """Captured 2026-07-14 from a Powerwall 3's ``networking_status``
    response (identifiers anonymized, structure verbatim). ``wifi`` is the
    active route; ``eth`` is populated but not active; ``gsm`` must never
    be considered.
    """

    REAL_CAPTURE_RESPONSE = {
        "response": {
            "wifi_config": {"ssid": "ANONYMIZED_SSID"},
            "wifi": {
                "mac_address": "ANONYMIZED_MAC_1",
                "enabled": True,
                "active_route": True,
                "ipv4_config": {
                    "dhcp_enabled": True,
                    "address": 3232235914,
                    "subnet_mask": 4294967040,
                    "gateway": 3232235777,
                },
                "connectivity_status": {
                    "connected_physical": True,
                    "connected_internet": True,
                    "connected_tesla": True,
                    "rssi": {"signal_strength_percent": {"value": 42}},
                },
                "device_state": 6,
                "device_state_reason": 1,
            },
            "eth": {
                "mac_address": "ANONYMIZED_MAC_2",
                "enabled": True,
                "ipv4_config": {
                    "dhcp_enabled": True,
                    "address": 3232258562,
                    "subnet_mask": 4294967040,
                },
                "connectivity_status": {"rssi": {"signal_strength_percent": {}}},
            },
            "gsm": {
                "enabled": True,
                "ipv4_config": {
                    "address": 168866907,
                    "subnet_mask": 4294967295,
                    "gateway": 168866907,
                },
                "connectivity_status": {
                    "connected_physical": True,
                    "connected_internet": True,
                    "connected_tesla": True,
                    "rssi": {"signal_strength_percent": {"value": 60}},
                },
            },
        }
    }

    async def test_real_captured_sample_selects_active_route_wifi(self) -> None:
        site = _make_site(self.REAL_CAPTURE_RESPONSE)

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")


class GatewayAddressSelectionTests(IsolatedAsyncioTestCase):
    async def test_eth_preferred_over_wifi(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": 3232235777},
                    },
                    "wifi": {
                        "active_route": True,
                        "ipv4_config": {"address": 3232235914},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.1")

    async def test_powerwall_internal_eth_skipped_for_wifi(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": 3232258562}},
                    "wifi": {"ipv4_config": {"address": 3232235914}},
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")

    async def test_falls_back_to_wifi_when_eth_has_no_address(
        self,
    ) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"enabled": True},
                    "wifi": {"ipv4_config": {"address": 3232235914}},
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")

    async def test_zero_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"active_route": True, "ipv4_config": {"address": 0}},
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_broadcast_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": 4294967295},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_fallback_skips_eth_with_zero_address(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": 0}},
                    "wifi": {"ipv4_config": {"address": 3232235914}},
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")

    async def test_gsm_only_returns_none(self) -> None:
        site = _make_site(
            {
                "response": {
                    "gsm": {
                        "active_route": True,
                        "ipv4_config": {"address": 168866907},
                    }
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_empty_response_returns_none(self) -> None:
        site = _make_site({"response": {}})

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_interfaces_missing_ipv4_config_return_none(self) -> None:
        site = _make_site(
            {"response": {"eth": {"enabled": True}, "wifi": {"enabled": True}}}
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_bare_body_without_response_envelope(self) -> None:
        site = _make_site(
            {"wifi": {"active_route": True, "ipv4_config": {"address": 3232235914}}}
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")


class GatewayAddressNetworkPreferenceTests(IsolatedAsyncioTestCase):
    """Two Powerwall 3s (leader + follower): Tesla reported the leader's
    ``eth`` as 192.168.90.2 with ``active_route`` set and a 192.168.1.254
    gateway, while the home network is 192.168.1.0/24 and only ``wifi`` is
    reachable from it.
    """

    TWO_POWERWALL_RESPONSE = {
        "response": {
            "eth": {
                "enabled": True,
                "active_route": True,
                "ipv4_config": {
                    "address": "192.168.90.2",
                    "subnet_mask": "255.255.255.0",
                    "gateway": "192.168.1.254",
                },
            },
            "wifi": {
                "enabled": True,
                "ipv4_config": {
                    "address": "192.168.1.252",
                    "subnet_mask": "255.255.255.0",
                    "gateway": "192.168.1.254",
                },
            },
        }
    }

    async def test_two_powerwalls_without_networks_skips_internal_eth(
        self,
    ) -> None:
        site = _make_site(self.TWO_POWERWALL_RESPONSE)

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.252")

    async def test_two_powerwalls_with_caller_network_picks_wifi(self) -> None:
        site = _make_site(self.TWO_POWERWALL_RESPONSE)

        result = await site.find_gateway_address([IPv4Network("192.168.1.0/24")])

        self.assertEqual(result, "192.168.1.252")

    async def test_caller_network_beats_ethernet_preference(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": "10.0.0.5"}},
                    "wifi": {"ipv4_config": {"address": "192.168.1.252"}},
                }
            }
        )

        result = await site.find_gateway_address(
            [IPv4Network("172.16.0.0/12"), IPv4Network("192.168.1.0/24")]
        )

        self.assertEqual(result, "192.168.1.252")

    async def test_no_caller_network_match_prefers_ethernet(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": "10.0.0.5"}},
                    "wifi": {"ipv4_config": {"address": "192.168.1.252"}},
                }
            }
        )

        result = await site.find_gateway_address([IPv4Network("172.16.0.0/12")])

        self.assertEqual(result, "10.0.0.5")

    async def test_single_powerwall_on_ethernet(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": "192.168.1.20"}},
                    "wifi": {"enabled": False},
                }
            }
        )

        result = await site.find_gateway_address([IPv4Network("192.168.1.0/24")])

        self.assertEqual(result, "192.168.1.20")

    async def test_wifi_only(self) -> None:
        site = _make_site(
            {"response": {"wifi": {"ipv4_config": {"address": "192.168.1.138"}}}}
        )

        result = await site.find_gateway_address([IPv4Network("192.168.1.0/24")])

        self.assertEqual(result, "192.168.1.138")

    async def test_no_usable_address_returns_none(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {"ipv4_config": {"address": "0.0.0.0"}},
                    "wifi": {"enabled": True},
                    "gsm": {"ipv4_config": {"address": "10.17.123.246"}},
                }
            }
        )

        result = await site.find_gateway_address([IPv4Network("10.0.0.0/8")])

        self.assertIsNone(result)


class GatewayAddressInternalNetworkTests(IsolatedAsyncioTestCase):
    """A Powerwall that dropped off the home network still reports its internal
    192.168.90.2 ``eth``. Some people have bridged into that network, so the
    address is offered last rather than withheld, and callers can tell it is
    internal (maintainer's correction to #257).
    """

    OFF_HOME_NETWORK_RESPONSE = {
        "response": {
            "eth": {
                "enabled": True,
                "ipv4_config": {
                    "dhcp_enabled": True,
                    "address": "192.168.90.2",
                    "subnet_mask": "255.255.255.0",
                },
            },
            "wifi": {"enabled": True},
            "gsm": {
                "enabled": True,
                "active_route": True,
                "ipv4_config": {"address": "10.17.123.246"},
            },
        }
    }

    async def test_only_internal_address_is_offered_and_identifiable(self) -> None:
        for name, networks in {
            "no networks": [],
            "home network": [IPv4Network("192.168.1.0/24")],
            "wide home network": [IPv4Network("192.168.0.0/16")],
            "container bridge": [IPv4Network("192.168.80.0/20")],
            "other part of the internal network": [IPv4Network("192.168.90.128/25")],
        }.items():
            with self.subTest(name):
                site = _make_site(self.OFF_HOME_NETWORK_RESPONSE)

                result = await site.find_gateway_address(networks)

                self.assertEqual(result, "192.168.90.2")
                self.assertIn(IPv4Address(result), POWERWALL_INTERNAL_NETWORK)

    async def test_wider_network_picks_wifi_over_internal_eth(self) -> None:
        for name, network in {
            "wide home network": IPv4Network("192.168.0.0/16"),
            "container bridge": IPv4Network("192.168.80.0/20"),
        }.items():
            with self.subTest(name):
                site = _make_site(
                    GatewayAddressNetworkPreferenceTests.TWO_POWERWALL_RESPONSE
                )

                result = await site.find_gateway_address([network])

                self.assertEqual(result, "192.168.1.252")

    async def test_caller_on_internal_network_gets_internal_address(self) -> None:
        for name, response in {
            "only address": self.OFF_HOME_NETWORK_RESPONSE,
            "wifi on another network": (
                GatewayAddressNetworkPreferenceTests.TWO_POWERWALL_RESPONSE
            ),
        }.items():
            with self.subTest(name):
                site = _make_site(response)

                result = await site.find_gateway_address(
                    [IPv4Network("192.168.90.0/24")]
                )

                self.assertEqual(result, "192.168.90.2")

    async def test_access_point_network_is_not_internal(self) -> None:
        site = _make_site(
            {"response": {"wifi": {"ipv4_config": {"address": "192.168.91.1"}}}}
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.91.1")
        self.assertNotIn(IPv4Address(result), POWERWALL_INTERNAL_NETWORK)


class GatewayAddressStringFormatTests(IsolatedAsyncioTestCase):
    """The API now also serves ipv4 fields as dotted-quad strings directly,
    alongside the legacy uint32 int form - both must decode to the same
    address. ``STRING_CAPTURE_RESPONSE`` is the real captured response body
    (2026-08-22), with ``eth`` carrying a gateway-internal address and
    ``wifi`` the real LAN address as the active route.
    """

    STRING_CAPTURE_RESPONSE = {
        "response": {
            "wifi_config": {"ssid": "ANONYMIZED_SSID"},
            "wifi": {
                "mac_address": "ANONYMIZED_MAC_1",
                "enabled": True,
                "active_route": True,
                "ipv4_config": {
                    "dhcp_enabled": True,
                    "address": "192.168.1.138",
                    "subnet_mask": "255.255.255.0",
                    "gateway": "192.168.1.1",
                },
                "connectivity_status": {
                    "connected_physical": True,
                    "connected_internet": True,
                    "connected_tesla": True,
                    "rssi": {"signal_strength_percent": 45},
                },
                "device_state": 6,
                "device_state_reason": 1,
            },
            "eth": {
                "mac_address": "ANONYMIZED_MAC_2",
                "enabled": True,
                "ipv4_config": {
                    "dhcp_enabled": True,
                    "address": "192.168.90.2",
                    "subnet_mask": "255.255.255.0",
                },
                "connectivity_status": {"rssi": {}},
            },
            "gsm": {
                "enabled": True,
                "ipv4_config": {
                    "address": "10.17.123.246",
                    "subnet_mask": "255.255.255.255",
                    "gateway": "10.17.123.246",
                },
                "connectivity_status": {
                    "connected_physical": True,
                    "connected_internet": True,
                    "connected_tesla": True,
                    "rssi": {"signal_strength_percent": 60},
                },
            },
        }
    }

    async def test_string_captured_sample_selects_active_route_wifi(self) -> None:
        site = _make_site(self.STRING_CAPTURE_RESPONSE)

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")

    async def test_string_address_matches_equivalent_uint32_address(self) -> None:
        string_site = _make_site(
            {"response": {"eth": {"ipv4_config": {"address": "192.168.1.138"}}}}
        )
        int_site = _make_site(
            {"response": {"eth": {"ipv4_config": {"address": 3232235914}}}}
        )

        string_result = await string_site.find_gateway_address()
        int_result = await int_site.find_gateway_address()

        self.assertEqual(string_result, "192.168.1.138")
        self.assertEqual(string_result, int_result)

    async def test_string_zero_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "0.0.0.0"},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_string_broadcast_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "255.255.255.255"},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_malformed_string_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "not-an-ip"},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_trailing_newline_address_is_undecodable(self) -> None:
        """``$`` in Python regex matches before a trailing newline, so a
        naive ``re.match`` (rather than ``fullmatch``/``\\Z``) would accept
        ``"192.168.1.138\\n"`` as valid. It must be rejected like any other
        malformed string.
        """
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "192.168.1.138\n"},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_surrounding_whitespace_address_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": " 192.168.1.138 "},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_trailing_newline_zero_sentinel_falls_back_to_wifi(self) -> None:
        """A trailing newline must not let ``"0.0.0.0\\n"`` slip past the
        regex undetected - it must be treated as undecodable (not as a
        validated ``0.0.0.0``) so the active-route ``eth`` interface is
        skipped and selection properly falls back to ``wifi``'s real
        address instead of either raising or returning the bad value.
        """
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "0.0.0.0\n"},
                    },
                    "wifi": {"ipv4_config": {"address": "192.168.1.138"}},
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertEqual(result, "192.168.1.138")

    async def test_trailing_newline_broadcast_sentinel_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": "255.255.255.255\n"},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_surrounding_whitespace_zero_sentinel_is_undecodable(self) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": " 0.0.0.0 "},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)

    async def test_surrounding_whitespace_broadcast_sentinel_is_undecodable(
        self,
    ) -> None:
        site = _make_site(
            {
                "response": {
                    "eth": {
                        "active_route": True,
                        "ipv4_config": {"address": " 255.255.255.255 "},
                    },
                }
            }
        )

        result = await site.find_gateway_address()

        self.assertIsNone(result)


class GatewayAddressInvalidResponseTests(IsolatedAsyncioTestCase):
    async def test_null_body_raises_invalid_response(self) -> None:
        site = _make_site(None)

        with self.assertRaises(InvalidResponse):
            await site.find_gateway_address()

    async def test_null_response_envelope_raises_invalid_response(self) -> None:
        site = _make_site({"response": None})

        with self.assertRaises(InvalidResponse):
            await site.find_gateway_address()

    async def test_unrecognized_non_dict_body_raises_invalid_response(self) -> None:
        site = _make_site("not-a-valid-shape")

        with self.assertRaises(InvalidResponse):
            await site.find_gateway_address()

    async def test_list_body_raises_invalid_response(self) -> None:
        site = _make_site([])

        with self.assertRaises(InvalidResponse):
            await site.find_gateway_address()
