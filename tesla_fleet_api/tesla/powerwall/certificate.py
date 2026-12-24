"""Read and check the gateway's TLS certificate fingerprint.

The gateway's certificate is self-signed, so its issuer, host name and expiry
prove nothing. The one useful check is whether it is the certificate the app
remembered at pairing.
"""

from __future__ import annotations

import re
from typing import Final

import aiohttp

from .exceptions import PowerwallConnectionError

_FINGERPRINT_RE: Final = re.compile(r"[0-9a-f]{64}")


def parse_fingerprint(fingerprint: str) -> bytes:
    """Return the digest for a SHA-256 fingerprint in hex, colons allowed.

    Raises :class:`ValueError` if it is not 64 hex digits.
    """
    digits = fingerprint.replace(":", "").lower()
    if not _FINGERPRINT_RE.fullmatch(digits):
        raise ValueError(
            "certificate_fingerprint must be a SHA-256 fingerprint of 64 hex digits"
        )
    return bytes.fromhex(digits)


async def get_certificate_fingerprint(host: str, timeout: float = 5.0) -> str:
    """Return the SHA-256 fingerprint of the certificate ``host`` presents.

    Call it once while pairing, store the result, and pass it to every later
    :class:`PowerwallClient` as ``certificate_fingerprint``. It completes the
    TLS handshake only: no password, request or signature is sent. The answer
    is whatever device is at ``host`` now, so pair on a network you trust.

    ``host`` takes the same forms as the client's ``host``. Raises
    :class:`PowerwallConnectionError` when it cannot connect within
    ``timeout`` seconds.
    """
    # aiohttp has no public way to read a peer certificate before it sends the
    # request. A fingerprint nothing can match makes it stop after the
    # handshake and report the real one, using the client's own TLS settings.
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                f"https://{host}/",
                ssl=aiohttp.Fingerprint(bytes(32)),
                timeout=aiohttp.ClientTimeout(total=timeout),
            ),
        ):
            pass
    except aiohttp.ServerFingerprintMismatch as err:
        return err.got.hex()
    except aiohttp.ClientError as err:
        raise PowerwallConnectionError(
            f"Could not read the certificate of {host}: {err}"
        ) from err
    except TimeoutError as err:
        raise PowerwallConnectionError(
            f"Timed out reading the certificate of {host}"
        ) from err
    raise PowerwallConnectionError(f"{host} presented no certificate")
