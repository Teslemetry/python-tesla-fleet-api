"""Retry of locally signed commands after an invalid signature fault.

Intent: https://github.com/Teslemetry/python-tesla-fleet-api/issues/272 - a
command refused with ``TeslaFleetMessageFaultInvalidSignature`` is re-signed
with the session info from the reply and sent once more, over the Fleet API
(HMAC) and Bluetooth (AES-GCM). Commands a service signs are sent once.

``SimulatedVehicle`` authenticates every command itself, from its own private
key and the wire bytes, so a retry only succeeds if it was signed correctly.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from itertools import repeat
from secrets import token_bytes
from typing import Any, NamedTuple
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock

from bleak.exc import BleakError
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from tesla_protocol.command.car_server_pb2 import Action, ActionStatus, Response
from tesla_protocol.command.signatures_pb2 import SessionInfo, SignatureType, Tag
from tesla_protocol.command.universal_message_pb2 import (
    Destination,
    Domain,
    MessageFault_E,
    RoutableMessage,
)

from tesla_fleet_api.exceptions import (
    InternalServerError,
    TeslaFleetMessageFaultIncorrectEpoch,
    TeslaFleetMessageFaultInvalidSignature,
    TeslaFleetMessageFaultInvalidTokenOrCounter,
)
from tesla_fleet_api.tesla.vehicle.bluetooth import VehicleBluetooth
from tesla_fleet_api.tesla.vehicle.signed import VehicleSigned
from tesla_fleet_api.teslemetry.teslemetry import Teslemetry
from tesla_fleet_api.tessie.tessie import Tessie

VIN = "5YJXCAE43LF123456"
INFOTAINMENT = Domain.DOMAIN_INFOTAINMENT
NO_FAULT = MessageFault_E.MESSAGEFAULT_ERROR_NONE
INVALID_SIGNATURE = MessageFault_E.MESSAGEFAULT_ERROR_INVALID_SIGNATURE
INVALID_COUNTER = MessageFault_E.MESSAGEFAULT_ERROR_INVALID_TOKEN_OR_COUNTER
INCORRECT_EPOCH = MessageFault_E.MESSAGEFAULT_ERROR_INCORRECT_EPOCH


def _tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag, len(value)]) + value


def _u32(value: int) -> bytes:
    return struct.pack(">I", value)


class SimulatedVehicle:
    """An infotainment computer paired with one client key."""

    def __init__(self, client_key: ec.EllipticCurvePrivateKey) -> None:
        key = ec.generate_private_key(ec.SECP256R1())
        self.public_key = key.public_key().public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint
        )
        self.shared_key = hashlib.sha1(
            key.exchange(ec.ECDH(), client_key.public_key())
        ).digest()[:16]
        self.include_session_info = True
        self.forced_faults: Iterator[int] = repeat(NO_FAULT)
        self.session_requests = 0
        self.faults: list[int] = []
        self.executed: list[Action] = []
        self.start_new_session()

    def start_new_session(self) -> None:
        self.epoch = token_bytes(16)
        self.started_at = time.time() - 100
        self.counter = 0

    def _subkey(self, label: bytes) -> bytes:
        return hmac.new(self.shared_key, label, hashlib.sha256).digest()

    def _add_session_info(self, reply: RoutableMessage, challenge: bytes) -> None:
        reply.session_info = SessionInfo(
            counter=self.counter,
            publicKey=self.public_key,
            epoch=self.epoch,
            clock_time=int(time.time() - self.started_at),
        ).SerializeToString()
        metadata = (
            _tlv(Tag.TAG_SIGNATURE_TYPE, bytes([SignatureType.SIGNATURE_TYPE_HMAC]))
            + _tlv(Tag.TAG_PERSONALIZATION, VIN.encode())
            + _tlv(Tag.TAG_CHALLENGE, challenge)
            + bytes([Tag.TAG_END])
        )
        reply.signature_data.session_info_tag.tag = hmac.new(
            self._subkey(b"session info"),
            metadata + reply.session_info,
            hashlib.sha256,
        ).digest()

    def _authenticate(self, msg: RoutableMessage) -> bytes | None:
        """Return the command, or None if its signature is wrong.

        The vehicle's own epoch goes into the metadata, so a command signed for
        an earlier session is an invalid signature, not an incorrect epoch.
        """
        encrypted = msg.signature_data.HasField("AES_GCM_Personalized_data")
        if encrypted:
            signature_type = SignatureType.SIGNATURE_TYPE_AES_GCM_PERSONALIZED
            signature = msg.signature_data.AES_GCM_Personalized_data
        else:
            signature_type = SignatureType.SIGNATURE_TYPE_HMAC_PERSONALIZED
            signature = msg.signature_data.HMAC_Personalized_data
        metadata = (
            _tlv(Tag.TAG_SIGNATURE_TYPE, bytes([signature_type]))
            + _tlv(Tag.TAG_DOMAIN, bytes([INFOTAINMENT]))
            + _tlv(Tag.TAG_PERSONALIZATION, VIN.encode())
            + _tlv(Tag.TAG_EPOCH, self.epoch)
            + _tlv(Tag.TAG_EXPIRES_AT, _u32(signature.expires_at))
            + _tlv(Tag.TAG_COUNTER, _u32(signature.counter))
            + (_tlv(Tag.TAG_FLAGS, _u32(msg.flags)) if msg.flags else b"")
            + bytes([Tag.TAG_END])
        )
        body = msg.protobuf_message_as_bytes
        if encrypted:
            try:
                body = AESGCM(self.shared_key).decrypt(
                    msg.signature_data.AES_GCM_Personalized_data.nonce,
                    body + signature.tag,
                    hashlib.sha256(metadata).digest(),
                )
            except InvalidTag:
                return None
        elif not hmac.compare_digest(
            signature.tag,
            hmac.new(
                self._subkey(b"authenticated command"), metadata + body, hashlib.sha256
            ).digest(),
        ):
            return None
        if signature.counter <= self.counter:
            raise AssertionError("The client reused a counter")
        self.counter = signature.counter
        return body

    def receive(self, data: bytes) -> RoutableMessage:
        msg = RoutableMessage.FromString(data)
        reply = RoutableMessage(
            from_destination=Destination(domain=INFOTAINMENT),
            to_destination=msg.from_destination,
            request_uuid=msg.uuid,
        )
        if msg.HasField("session_info_request"):
            self.session_requests += 1
            self._add_session_info(reply, msg.uuid)
            return reply

        fault = next(self.forced_faults)
        command = None if fault else self._authenticate(msg)
        if command is None:
            fault = fault or INVALID_SIGNATURE
            reply.signedMessageStatus.signed_message_fault = fault  # pyright: ignore[reportAttributeAccessIssue]
            if self.include_session_info:
                self._add_session_info(reply, msg.uuid)
        else:
            self.executed.append(Action.FromString(command))
            reply.protobuf_message_as_bytes = Response(
                actionStatus=ActionStatus()
            ).SerializeToString()
        self.faults.append(fault)
        return reply


def _fleet_vehicle() -> tuple[VehicleSigned[Any], SimulatedVehicle]:
    parent = MagicMock()
    parent.private_key = ec.generate_private_key(ec.SECP256R1())
    simulated = SimulatedVehicle(parent.private_key)

    async def request(_method: Any, _path: str, json: dict[str, str]) -> dict[str, str]:
        reply = simulated.receive(base64.b64decode(json["routable_message"]))
        return {"response": base64.b64encode(reply.SerializeToString()).decode()}

    parent._request = request
    return VehicleSigned(parent, VIN), simulated


def _bluetooth_vehicle() -> tuple[VehicleBluetooth[Any], SimulatedVehicle]:
    parent = MagicMock()
    parent.private_key = ec.generate_private_key(ec.SECP256R1())
    simulated = SimulatedVehicle(parent.private_key)
    vehicle = VehicleBluetooth(parent, VIN)

    async def write(_uuid: str, payload: bytes, _response: bool) -> None:
        if int.from_bytes(payload[:2], "big") != len(payload) - 2:
            raise BleakError("bad length prefix")
        vehicle._on_message(simulated.receive(bytes(payload[2:])))

    vehicle.connect_if_needed = AsyncMock()  # type: ignore[method-assign]
    vehicle.client = MagicMock()
    vehicle.client.write_gatt_char = write
    return vehicle, simulated


TRANSPORTS = {"fleet": _fleet_vehicle, "bluetooth": _bluetooth_vehicle}


class Outcome(NamedTuple):
    """What the simulated vehicle saw after the first, successful command."""

    faults: list[int]
    executed: list[bool]
    session_requests: int


class LocallySignedRetryTests(IsolatedAsyncioTestCase):
    async def _turn_sentry_off(
        self,
        transport: str,
        *,
        new_session: bool = False,
        include_session_info: bool = True,
        forced_faults: Iterator[int] | None = None,
        raises: type[BaseException] | None = None,
    ) -> Outcome:
        """Open a session with one good command, then send the one under test."""
        vehicle, simulated = TRANSPORTS[transport]()
        await vehicle.set_sentry_mode(True)
        simulated.faults.clear()
        simulated.executed.clear()
        simulated.session_requests = 0

        if new_session:
            simulated.start_new_session()
        simulated.include_session_info = include_session_info
        if forced_faults is not None:
            simulated.forced_faults = forced_faults

        if raises is None:
            result = await vehicle.set_sentry_mode(False)
            self.assertTrue(result["response"]["result"])
        else:
            with self.assertRaises(raises):
                await vehicle.set_sentry_mode(False)
        return Outcome(
            simulated.faults,
            [
                action.vehicleAction.vehicleControlSetSentryModeAction.on
                for action in simulated.executed
            ],
            simulated.session_requests,
        )

    async def test_recovers_with_the_session_info_in_the_reply(self) -> None:
        for transport in TRANSPORTS:
            with self.subTest(transport=transport):
                self.assertEqual(
                    await self._turn_sentry_off(transport, new_session=True),
                    Outcome([INVALID_SIGNATURE, NO_FAULT], [False], 0),
                )

    async def test_raises_after_two_sends_without_session_info(self) -> None:
        for transport in TRANSPORTS:
            with self.subTest(transport=transport):
                self.assertEqual(
                    await self._turn_sentry_off(
                        transport,
                        new_session=True,
                        include_session_info=False,
                        raises=TeslaFleetMessageFaultInvalidSignature,
                    ),
                    Outcome([INVALID_SIGNATURE] * 2, [], 0),
                )

    async def test_raises_after_two_sends_when_the_fault_repeats(self) -> None:
        for transport in TRANSPORTS:
            with self.subTest(transport=transport):
                self.assertEqual(
                    await self._turn_sentry_off(
                        transport,
                        forced_faults=repeat(INVALID_SIGNATURE),
                        raises=TeslaFleetMessageFaultInvalidSignature,
                    ),
                    Outcome([INVALID_SIGNATURE] * 2, [], 0),
                )

    async def test_epoch_and_counter_faults_raise_after_four_sends(self) -> None:
        for transport in TRANSPORTS:
            for fault, raises in (
                (INCORRECT_EPOCH, TeslaFleetMessageFaultIncorrectEpoch),
                (INVALID_COUNTER, TeslaFleetMessageFaultInvalidTokenOrCounter),
            ):
                with self.subTest(transport=transport, raises=raises.__name__):
                    self.assertEqual(
                        await self._turn_sentry_off(
                            transport, forced_faults=repeat(fault), raises=raises
                        ),
                        Outcome([fault] * 4, [], 0),
                    )

    async def test_signature_retry_is_counted_apart_from_other_faults(self) -> None:
        for transport in TRANSPORTS:
            with self.subTest(transport=transport, order="after another fault"):
                faults = [INCORRECT_EPOCH, INVALID_SIGNATURE, NO_FAULT]
                self.assertEqual(
                    await self._turn_sentry_off(transport, forced_faults=iter(faults)),
                    Outcome(faults, [False], 0),
                )
            with self.subTest(transport=transport, order="around another fault"):
                faults = [INVALID_SIGNATURE, INCORRECT_EPOCH, INVALID_SIGNATURE]
                self.assertEqual(
                    await self._turn_sentry_off(
                        transport,
                        forced_faults=iter(faults),
                        raises=TeslaFleetMessageFaultInvalidSignature,
                    ),
                    Outcome(faults, [], 0),
                )


class ServiceSignedTests(IsolatedAsyncioTestCase):
    async def test_teslemetry_and_tessie_send_once(self) -> None:
        response = MagicMock(
            status=500,
            ok=False,
            content_type="application/json",
            url="https://example.com",
            headers={},
        )
        response.json = AsyncMock(
            return_value={
                "response": None,
                "error": "Command signature/MAC is incorrect. Use included "
                "session info to update session and try again",
            }
        )

        @asynccontextmanager
        async def respond(*_args: Any, **_kwargs: Any):
            yield response

        for api in (Teslemetry, Tessie):
            with self.subTest(api=api.__name__):
                session = MagicMock()
                session.request.side_effect = respond
                vehicle = api(session=session, access_token="token").vehicles.create(
                    VIN
                )
                with self.assertRaises(InternalServerError):
                    await vehicle.set_sentry_mode(False)
                session.request.assert_called_once()
