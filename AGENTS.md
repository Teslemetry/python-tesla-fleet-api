## Project Overview

Python library (`tesla_fleet_api`) with async clients for Tesla Fleet API,
Teslemetry, Tessie and vehicle BLE. Published to PyPI as `tesla-fleet-api`.

## Development Commands

```bash
uv sync                                 # install
uv run pyright tesla_fleet_api          # type check (strict)
uv run ruff check tesla_fleet_api tests # lint (as CI runs it)
uv run pytest tests
```

CI does not check formatting and the tree is not `ruff format`-clean. Run
`ruff format` only on the files you change; on a whole directory it rewrites
unrelated files.

Tests use `unittest.IsolatedAsyncioTestCase` collected by pytest (no
`pytest-asyncio`), except `tests/powerwall/`, whose plain `async def` tests run
through its `conftest.py`. BLE command tests build on `MockedBleTransportTestCase`
(`tests/ble_mocked_transport.py`), which needs no real BLE/GATT connection.

## API References

- Tesla Fleet: https://developer.tesla.com/docs/fleet-api/endpoints/vehicle-endpoints
- Tessie: https://developer.tessie.com/llms.txt
- Teslemetry: http://api.teslemetry.com/openapi.yaml
- Library docs: `docs/`. Measured live-vehicle BLE timings: `OBSERVATIONS.md`
  (record new experiment results there).

## Release

Merging a version-bump PR publishes it. Bump `version` in `pyproject.toml` and
`__version__` in `tesla_fleet_api/__init__.py`, run `uv lock` (CI uses
`uv sync --locked`), and merge a `Bump version to X.Y.Z` PR that changes only
those three files. When `main` holds a version with no `vX.Y.Z` tag,
`release.yml` publishes to PyPI via OIDC trusted publishing in the `pypi`
environment, then creates the tag and the GitHub release. That environment has
**no required reviewers**: merging the version-bump PR is the publish approval.
Keep `release.yml` a plain top-level workflow, never
`workflow_call` — the trusted publisher is bound to `release.yml` + `pypi`.

## Dependencies

- Protobuf bindings come from the `tesla-protocol` PyPI package
  (`tesla_protocol.command.<module>_pb2`); `tesla/vehicle/proto/` holds only
  re-export shims. There is no local regeneration step: bump the pin instead,
  floor and major cap together (`>=X.Y.Z,<X+1`). A major release renames fields.
- **Home Assistant pin**: protobuf refuses gencode newer than the runtime. Before
  bumping `tesla-protocol`, check HA core's `protobuf` pin
  (`homeassistant/package_constraints.txt`) and keep our `protobuf` floor in sync.
- Do not add dependencies on aiopowerwall or `teslemetry-stream`. The Powerwall
  LAN client lives in `tesla/powerwall/`; `BleBroadcastStreamGlue` writes to the
  structural `StreamSink` `Protocol`.
- `firmware_compare`/`firmware_at_least` (`util.py`) must be used for firmware
  strings (`"2025.10" < "2025.9"` as strings). No version-parsing dependency.

## Code Rules

- pyright strict; `TYPE_CHECKING` guards for circular imports.
- Enums are the custom `StrEnum`/`IntEnum` in `const.py`, not stdlib. `Region`
  is a `Literal`. camelCase for attributes that mirror API structure
  (`energySites`, `createFleet`); snake_case for endpoint methods.
- All exceptions inherit `TeslaFleetError(Exception)`, except
  `tesla/powerwall/exceptions.py`, which has its own base. `except Exception`
  catches `TeslaFleetError`: put `except TeslaFleetError: raise` before a handler
  that would wrongly relabel or swallow one, or repeat a command. A handler that
  logs and re-raises, or tolerates every failure on purpose, needs none.
- BLE transport catch sites must catch both `bleak.exc.BleakError` and builtin
  `TimeoutError` (bleak-esphome raises a bare `TimeoutError`).
- Proto coverage: `tests/test_proto_coverage_lock.py` fails on any
  `VehicleAction`/`GetVehicleData` field that is neither wrapped nor listed. On a
  `tesla-protocol` bump, wrap the fields someone needs and list the rest with a
  reason, in one of the reasoned sets. Never special-case one in the test logic.
- REST coverage: `tests/test_rest_coverage_lock.py` fails on a Tesla command
  or energy name with no `VehicleFleet`/`EnergySite` method and no reason. The
  weekly `tesla-rest-names.yml` run reports changes to add to
  `tests/fixtures/tesla_rest_names.json`.
- A protobuf `EnumTypeWrapper` is not callable like an `IntEnum`; pass its values.
- Typed accessors over undocumented raw-dict responses: check `key in payload`,
  never `payload.get(key) or default`. A `None` body or unknown shape raises
  `InvalidResponse`; only a well-formed empty response parses to empty. Widen
  `const.py` enums only against a live sample. Keep the untyped escape hatch.
- `register_client()` is Teslemetry-only. Do not add Fleet API or Tessie
  equivalents speculatively.
- SS256 JWS signing (`tesla/jws.py`) is locked by Go SDK vectors in
  `tests/fixtures/ss256_vectors.json`: regenerate with `ss256_vectors_gen.go`,
  never hand-edit, and do not add low-`s` normalisation.

## Router and Energy Sites

- Failover can double-execute a non-idempotent command that failed mid-flight.
  `BluetoothUnconfirmedCommand` must propagate without replay.
- `set_island_mode`/`go_off_grid`/`reconnect_grid` **must never send the unsigned
  `grpc_command`**: it is acknowledged but does not move the contactor. Without a
  signing key, Fleet `EnergySite` raises `SignedCommandRequired`, and
  `TeslemetryEnergySite` calls Teslemetry's server-signed route. Only a signed
  path actuates; verify state after.
- `TeslemetryEnergySite` without a signing key calls only dedicated Teslemetry api
  routes, never the generic command route. If a route is missing, add it to the
  api first; do not ship a fallback. With a key, it signs and uses `device_command`.
- Keep `operation`, `backup` and `grid_import_export` all implemented on the local
  Powerwall backend. All three write the gateway `config.json`; when only the export
  rule went through the cloud, it was accepted but never applied. `EnergySiteRouter`
  picks a backend per call, so a lost connection can still split them.

## Cross-Transport Rules

- Add a `_transport_name` `ClassVar` to every new `Commands`/`TeslaFleetApi`
  subclass; command log line shapes are locked by `tests/test_command_logging.py`.
- The same-named command on REST `VehicleFleet` and BLE `Commands` must build an
  equivalent instruction from identical args. Check
  `tests/test_cross_transport_parity.py` for known form gaps before "fixing" one.

## BLE

User-facing behaviour lives in `docs/bluetooth_vehicles.md`. Do not break these:

- Reference `bleak.BleakClient`/`bleak.BleakScanner` at call time, never
  `from bleak import ...`: Home Assistant replaces them at runtime. Tests patch
  the `bleak.*` names.
- **Mutating-command timeouts are inconclusive**: the car may have executed.
  Never blind-retry a non-idempotent command (toggle, step, schedule add/remove)
  on a timeout; verify by absolute state, not invocation count.
- In `_send`, only `BleakCharacteristicNotFoundError` is provably pre-submission
  and may become `BluetoothTransportError` (retryable). Every other write error
  is delivery-unknown.
- **`pair()` must never re-send the whitelist op** — it re-prompts the user.
- A `session_info` reply that fails authentication is re-requested, never trusted.
- **`False`, not `None`, disables signing** for `private_key`/`key`. `None` falls
  back to the parent key and must keep raising `ValueError("No private key.")`.
  Test identity (`is False`/`is not None`), never truthiness. `pair()`'s fast path
  skips `_handshake`, so any new signed-session entry point needs its own guard.
- **Individual doors have no reliable powered close** (Model 3). Never automate a
  snapshot→act→verify→restore cycle across an individual door-open command.

## Maintaining this file

Keep only context an agent cannot get by reading the code. Point to the
authoritative file or command instead of restating it. Prefer pruning to
appending; deep task-specific knowledge belongs in a repo skill.
