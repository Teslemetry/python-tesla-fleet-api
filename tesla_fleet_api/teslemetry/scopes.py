"""What a Teslemetry connection may not do, by scope."""

from collections.abc import Iterable
from typing import Final

from tesla_fleet_api.const import Scope

# Named in /api/metadata, which narrows Tesla's grant by the token's limits.
_METADATA_SCOPES: Final = frozenset(
    {
        Scope.USER_DATA,
        Scope.VEHICLE_DEVICE_DATA,
        Scope.VEHICLE_LOCATION,
        Scope.VEHICLE_CHARGING_CMDS,
        Scope.ENERGY_DEVICE_DATA,
        Scope.ENERGY_CMDS,
    }
)
_COMMAND_FAMILIES: Final = tuple(
    scope for scope in Scope if scope.startswith(f"{Scope.VEHICLE_CMDS}:")
)
# Named only in the token answer's ``scope``.
_TOKEN_SCOPES: Final = frozenset(
    {
        *_COMMAND_FAMILIES,
        Scope.ACTIVITY_READ,
        Scope.ACTIVITY_EDIT,
        Scope.RECORDING_READ,
        Scope.AUTOMATION_READ,
        Scope.AUTOMATION_WRITE,
    }
)


def missing_scopes(
    requested: Iterable[str],
    metadata_scopes: Iterable[str],
    token_scope: str | None,
) -> list[Scope]:
    """Name the requested scopes a Teslemetry connection does not have.

    Data and energy command scopes are read from ``metadata_scopes``. Vehicle
    commands and Teslemetry's own scopes are read from ``token_scope``, because
    the metadata does not name single command families. So ``vehicle_cmds``
    declined at Tesla is not reported here.

    Args:
        requested: The scopes the app asked for when it was connected.
        metadata_scopes: ``scopes`` from ``Teslemetry.metadata()``.
        token_scope: ``scope`` from the OAuth token answer, names separated by
            spaces. ``None``, when the answer had none, means no limit.

    Returns:
        The missing scopes in the order requested, each once. When
        ``vehicle_cmds`` was requested and only some families are missing,
        each missing family is named instead; ``vehicle_cmds`` is returned only
        when every family is missing. Sign-in scopes such as ``offline_access``
        and unknown names are ignored.
    """
    in_metadata = set(metadata_scopes)
    in_token = None if token_scope is None else set(token_scope.split())
    if in_token is not None and Scope.VEHICLE_CMDS in in_token:
        in_token.update(_COMMAND_FAMILIES)

    missing: dict[Scope, None] = {}
    for name in requested:
        if name in _METADATA_SCOPES:
            if name not in in_metadata:
                missing[Scope(name)] = None
        elif in_token is None:
            continue
        elif name == Scope.VEHICLE_CMDS:
            families = [f for f in _COMMAND_FAMILIES if f not in in_token]
            if len(families) == len(_COMMAND_FAMILIES):
                families = [Scope.VEHICLE_CMDS]
            missing.update(dict.fromkeys(families))
        elif name in _TOKEN_SCOPES and name not in in_token:
            missing[Scope(name)] = None
    return list(missing)
