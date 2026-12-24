"""Hide PINs, passwords and tokens in values that are about to be logged."""

import re
from typing import Any, cast

REDACTED = "[redacted]"

# Lower-cased with separators removed. Same names as node-tesla-fleet-api's
# src/log.ts, so both libraries hide the same fields. A signed
# routable_message is replayable until it expires and carries PINs in the clear.
_SECRET_KEYS = frozenset(
    {
        "accesstoken",
        "clientsecret",
        "idtoken",
        "password",
        "pin",
        "privatekey",
        "refreshtoken",
        "routablemessage",
        "token",
        "tokens",
    }
)

_SECRET_QUERY = re.compile(
    r"(?<![a-z0-9_-])([_-]*(?:"
    + "|".join("[_-]*".join(key) for key in sorted(_SECRET_KEYS))
    + r")[_-]*=)[^&#\s]*",
    re.IGNORECASE,
)


def _is_secret_key(key: Any) -> bool:
    return str(key).replace("_", "").replace("-", "").lower() in _SECRET_KEYS


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: REDACTED if _is_secret_key(key) else _redact(item)
            for key, item in cast("dict[Any, Any]", value).items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in cast("list[Any]", value)]
    return value


def redact(value: Any) -> Any:
    """Copy ``value`` with the value of every secret key replaced, at any depth."""
    try:
        return _redact(value)
    except RecursionError:
        # The JSON decoder accepts deeper nesting than Python can recurse
        # into, and logging must not fail a request that succeeded.
        return REDACTED


def redact_url(text: object) -> str:
    """``str(text)`` with secret query values replaced, wherever a URL appears in it.

    aiohttp puts the full request URL in some error messages, and Tessie takes
    PINs as query parameters. A value runs to the next ``&``, ``#`` or space, so
    punctuation closing a quoted URL is hidden with it.
    """
    return _SECRET_QUERY.sub(rf"\1{REDACTED}", str(text))
