"""Typed exceptions raised by the Powerwall LAN client."""

from __future__ import annotations


class PowerwallError(Exception):
    """Base class for all Powerwall LAN client errors."""


class PowerwallConnectionError(PowerwallError):
    """The Powerwall gateway could not be reached or the request timed out."""

    # tesla_fleet_api's Router fails over to the next backend only on errors
    # marked failover-safe: the local gateway gave no usable answer.
    failover_safe = True


class PowerwallAuthenticationError(PowerwallError):
    """Authentication with the Powerwall failed.

    Raised for HTTP 401/403 from `/api/login/Basic` or for v1r message faults
    that indicate an unregistered or inactive RSA key.
    """

    # tesla_fleet_api's Router fails over to the next backend only on errors
    # marked failover-safe: the local gateway gave no usable answer.
    failover_safe = True


class PowerwallCertificateError(PowerwallError):
    """The gateway's certificate is not the one remembered at pairing.

    Raised only when the client validates the certificate. The refused request
    was not sent. ``expected`` and ``presented`` are SHA-256 fingerprints as 64
    lowercase hex digits; ``presented`` is None when the peer showed no
    certificate.
    """

    # The refused request never left this process, so another backend can run
    # it without executing it twice.
    failover_safe = True

    def __init__(self, host: str, expected: str, presented: str | None) -> None:
        self.host = host
        self.expected = expected
        self.presented = presented
        super().__init__(
            f"The certificate presented by {host} is not the one remembered at "
            f"pairing (expected {expected}, got {presented or 'none'})"
        )


class PowerwallRateLimitError(PowerwallError):
    """The Powerwall returned 429/503 — back off before retrying."""

    # tesla_fleet_api's Router fails over to the next backend only on errors
    # marked failover-safe: the local gateway gave no usable answer.
    failover_safe = True


class PowerwallProtocolError(PowerwallError):
    """The Powerwall returned an unexpected response (bad protobuf, JSON, etc.)."""


class PowerwallEmptyReplyError(PowerwallProtocolError):
    """The gateway answered a v1r request with no inner message.

    Only commands whose success carries no fields
    (``remove_authorized_client`` and the manual backup cancel) accept this
    reply; every other request treats it as a protocol error.
    """


class PowerwallFaultError(PowerwallError):
    """A signed v1r request returned a non-NONE message_fault.

    The fault enum name is exposed via :pyattr:`fault`.
    """

    def __init__(self, fault: str, message: str | None = None) -> None:
        self.fault = fault
        super().__init__(message or f"Powerwall returned message fault: {fault}")


class PowerwallCommandError(PowerwallProtocolError):
    """The gateway answered a v1r command with an error status.

    The reply carried ``common.error_response`` (a ``google.rpc.Status``) in
    place of the expected response. The status code and message are exposed
    via :pyattr:`code` and :pyattr:`status_message`.
    """

    def __init__(self, command: str, code: int, status_message: str) -> None:
        self.command = command
        self.code = code
        self.status_message = status_message
        super().__init__(
            f"Powerwall rejected {command}: {status_message or 'no message'} "
            f"(status code {code})"
        )


class PowerwallNotSupportedError(PowerwallCommandError):
    """The gateway firmware does not implement the requested v1r command.

    Raised for status code 12 (``UNIMPLEMENTED``).
    """
