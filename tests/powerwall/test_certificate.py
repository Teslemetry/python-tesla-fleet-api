"""The opt-in check that a gateway still presents its paired certificate.

Intent: the maintainer asked for an optional check, off by default, that accepts
only the certificate remembered at pairing. Nothing secret and nothing signed may
reach a gateway whose certificate was refused.

Every test talks real TLS to a simulated gateway on the loopback interface.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer, unused_port
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from tesla_protocol.energy_device import signed_message_pb2, transport_pb2

from tesla_fleet_api.tesla.energy_signing import EnergyDeviceSigner
from tesla_fleet_api.tesla.powerwall import (
    PowerwallCertificateError,
    PowerwallClient,
    PowerwallConnectionError,
    PowerwallProtocolError,
    get_certificate_fingerprint,
)

DIN = "1707000-11-J--TG123456789ABC"
PASSWORD = "MyWiFiPassword123"
CONFIG = Path(__file__).parent / "fixtures" / "powerwall_config.json"
PEM = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.TraditionalOpenSSL,
    serialization.NoEncryption(),
)


class SimulatedGateway:
    """A gateway with its own self-signed certificate, recording each request."""

    def __init__(self, tmp_path: Path, name: str) -> None:
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        now = datetime.datetime.now(datetime.UTC)
        certificate = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256())
        )
        self.fingerprint = hashlib.sha256(
            certificate.public_bytes(serialization.Encoding.DER)
        ).hexdigest()
        pem = tmp_path / f"{name}.pem"
        pem.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            + certificate.public_bytes(serialization.Encoding.PEM)
        )
        self._ssl = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self._ssl.load_cert_chain(pem)
        self.config: dict[str, Any] = json.loads(CONFIG.read_text())
        self.requests: list[str] = []
        self.redirect_login_to: str | None = None

    @asynccontextmanager
    async def serve(self, port: int) -> AsyncIterator[None]:
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self._handle)
        server = TestServer(app, scheme="https", port=port)
        await server.start_server(ssl=self._ssl)
        try:
            yield
        finally:
            await server.close()

    async def _handle(self, request: web.Request) -> web.Response:
        self.requests.append(request.path)
        if request.path == "/api/login/Basic":
            if self.redirect_login_to is not None:
                raise web.HTTPTemporaryRedirect(self.redirect_login_to)
            return web.json_response({"token": "token"})
        if request.path == "/tedapi/din":
            return web.Response(body=DIN.encode())
        if request.path == "/tedapi/v1r":
            # The real gateway is not known to take a chunked body.
            assert request.content_length is not None
            return web.Response(body=self._answer(await request.read()))
        return web.Response(status=404)

    def _answer(self, body: bytes) -> bytes:
        message = signed_message_pb2.RoutableMessage.FromString(body)
        assert message.signature_data.rsa_data.signature
        envelope = transport_pb2.MessageEnvelope.FromString(
            message.protobuf_message_as_bytes
        )
        reply = transport_pb2.MessageEnvelope()
        if envelope.filestore.HasField("read_file_request"):
            answer = reply.filestore.read_file_response
            answer.file.blob = json.dumps(self.config).encode()
            answer.hash = b"hash"
        elif envelope.filestore.HasField("update_file_request"):
            self.config = json.loads(envelope.filestore.update_file_request.file.blob)
            reply.filestore.update_file_response.SetInParent()
        else:
            reply.teg.set_island_mode_response.SetInParent()
        routable = signed_message_pb2.RoutableMessage()
        routable.protobuf_message_as_bytes = reply.SerializeToString()
        return routable.SerializeToString()


def _client(port: int, **kwargs: Any) -> PowerwallClient:
    return PowerwallClient(
        host=f"127.0.0.1:{port}",
        gateway_password=PASSWORD,
        rsa_private_key_pem=PEM,
        **kwargs,
    )


async def test_remembered_certificate_allows_a_settings_change(tmp_path: Path) -> None:
    gateway = SimulatedGateway(tmp_path, "paired")
    port = unused_port()
    async with gateway.serve(port):
        remembered = await get_certificate_fingerprint(f"127.0.0.1:{port}")
        assert remembered == gateway.fingerprint
        assert gateway.requests == []

        async with _client(
            port, validate_certificate=True, certificate_fingerprint=remembered
        ) as client:
            await client.set_operation_mode("backup")

    assert gateway.config["default_real_mode"] == "backup"


async def test_other_certificate_is_refused_before_the_password(tmp_path: Path) -> None:
    paired = SimulatedGateway(tmp_path, "paired")
    other = SimulatedGateway(tmp_path, "other")
    port = unused_port()
    async with (
        other.serve(port),
        _client(
            port,
            validate_certificate=True,
            certificate_fingerprint=paired.fingerprint,
        ) as client,
    ):
        with pytest.raises(PowerwallCertificateError) as caught:
            await client.connect()

    assert caught.value.host == f"127.0.0.1:{port}"
    assert caught.value.expected == paired.fingerprint
    assert caught.value.presented == other.fingerprint
    assert other.requests == []


async def test_certificate_changed_after_connecting_gets_nothing_signed(
    tmp_path: Path,
) -> None:
    paired = SimulatedGateway(tmp_path, "paired")
    other = SimulatedGateway(tmp_path, "other")
    port = unused_port()
    async with _client(
        port, validate_certificate=True, certificate_fingerprint=paired.fingerprint
    ) as client:
        async with paired.serve(port):
            await client.set_island_mode(off_grid=False)
        async with other.serve(port):
            with patch.object(
                EnergyDeviceSigner, "sign", autospec=True, side_effect=AssertionError
            ) as sign:
                # The island command signs at once; the mode change reads first.
                with pytest.raises(PowerwallCertificateError):
                    await client.set_island_mode(off_grid=True)
                with pytest.raises(PowerwallCertificateError):
                    await client.set_operation_mode("backup")
                # A bearer-token read must not hand over the token either.
                with pytest.raises(PowerwallCertificateError):
                    await client.get_battery_soe()
            assert sign.call_count == 0

    assert other.requests == []


@pytest.mark.parametrize(
    "options",
    [{}, {"validate_certificate": False, "certificate_fingerprint": "ab" * 32}],
)
async def test_any_certificate_is_accepted_when_not_validating(
    tmp_path: Path, options: dict[str, Any]
) -> None:
    gateway = SimulatedGateway(tmp_path, "any")
    port = unused_port()
    async with gateway.serve(port), _client(port, **options) as client:
        await client.set_operation_mode("backup")

    assert gateway.config["default_real_mode"] == "backup"


async def test_unchecked_pooled_connection_is_not_reused(tmp_path: Path) -> None:
    """Apps share one session, so an unchecked client may have opened sockets."""
    paired = SimulatedGateway(tmp_path, "paired")
    other = SimulatedGateway(tmp_path, "other")
    port = unused_port()
    async with other.serve(port), aiohttp.ClientSession() as session:
        await _client(port, session=session).connect()
        other.requests.clear()
        with pytest.raises(PowerwallCertificateError):
            await _client(
                port,
                session=session,
                validate_certificate=True,
                certificate_fingerprint=paired.fingerprint,
            ).connect()

    assert other.requests == []


async def test_redirect_is_not_followed_while_validating(tmp_path: Path) -> None:
    gateway = SimulatedGateway(tmp_path, "paired")
    gateway.redirect_login_to = "/elsewhere"
    port = unused_port()
    async with (
        gateway.serve(port),
        _client(
            port,
            validate_certificate=True,
            certificate_fingerprint=gateway.fingerprint,
        ) as client,
    ):
        with pytest.raises(PowerwallProtocolError):
            await client.connect()

    assert gateway.requests == ["/api/login/Basic"]


async def test_fingerprint_of_an_unreachable_gateway_is_a_connection_error() -> None:
    with pytest.raises(PowerwallConnectionError):
        await get_certificate_fingerprint(f"127.0.0.1:{unused_port()}")


@pytest.mark.parametrize(
    "options",
    [
        {"validate_certificate": True},
        {"validate_certificate": True, "certificate_fingerprint": ""},
        {"validate_certificate": True, "certificate_fingerprint": "ab" * 20},
        {"validate_certificate": True, "certificate_fingerprint": "zz" * 32},
        {"certificate_fingerprint": "ab" * 32},
    ],
)
@pytest.mark.parametrize("create", [PowerwallClient, PowerwallClient.legacy_gateway])
async def test_unusable_options_are_refused_at_construction(
    create: Any, options: dict[str, Any]
) -> None:
    """A misconfigured check must not look like protection."""
    with pytest.raises(ValueError, match="certificate"):
        create(gateway_password=PASSWORD, rsa_private_key_pem=PEM, **options)


async def test_legacy_gateway_checks_a_fingerprint_in_openssl_form(
    tmp_path: Path,
) -> None:
    gateway = SimulatedGateway(tmp_path, "paired")
    other = SimulatedGateway(tmp_path, "other")
    # `openssl x509 -fingerprint -sha256` prints upper-case pairs with colons.
    digits = gateway.fingerprint.upper()
    printed = ":".join(digits[i : i + 2] for i in range(0, 64, 2))
    port = unused_port()
    async with PowerwallClient.legacy_gateway(
        host=f"127.0.0.1:{port}",
        gateway_password=PASSWORD,
        rsa_private_key_pem=PEM,
        validate_certificate=True,
        certificate_fingerprint=printed,
    ) as client:
        async with other.serve(port):
            with pytest.raises(PowerwallCertificateError):
                await client.connect()
        async with gateway.serve(port):
            assert await client.connect() == DIN
