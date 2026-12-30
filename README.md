# Tesla Fleet API

Tesla Fleet API is a Python library that provides an interface to interact with Tesla's Fleet API, including signed commands and encrypted local Bluetooth (BLE) communication. It also supports interactions with Teslemetry and Tessie services.

## Features

- Fleet API for vehicles
- Fleet API for energy sites
- Fleet API with signed vehicle commands
- Bluetooth for vehicles
- Routing and failover across backends for vehicles and energy sites (e.g. Bluetooth/local primary, cloud fallback)
- Teslemetry integration
- Tessie integration

## Installation

You can install the library using pip:

```bash
pip install tesla-fleet-api
```

## Usage

### Authentication

The `TeslaFleetOAuth` class provides methods that help with authenticating to the Tesla Fleet API. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import TeslaFleetOAuth

async def main():
    async with aiohttp.ClientSession() as session:
        oauth = TeslaFleetOAuth(
            session=session,
            client_id="<client_id>",
            client_secret="<client_secret>",
            redirect_uri="<redirect_uri>",
        )

        # Get the login URL and navigate the user to it
        login_url = oauth.get_login_url(scopes=["openid", "email", "offline_access"])
        print(f"Please go to {login_url} and authorize access.")

        # After the user authorizes access, they will be redirected to the redirect_uri with a code
        code = input("Enter the code you received: ")

        # Exchange the code for a refresh token
        await oauth.get_refresh_token(code)
        print(f"Access token: {oauth.access_token}")
        print(f"Refresh token: {oauth.refresh_token}")
        # Dont forget to store the refresh token so you can use it again later

asyncio.run(main())
```

### Fleet API for Vehicles

The `TeslaFleetApi` class provides methods to interact with the Fleet API for vehicles. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import TeslaFleetApi
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )

        try:
            data = await api.vehicles.list()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

For more detailed examples, see [Fleet API for Vehicles](docs/fleet_api_vehicles.md).

### Read-only vehicles

Pass `read_only=True` when creating a vehicle to prevent accidental commands.
This is a safeguard against mistakes, not access control. Where available,
use a Tesla token without the `vehicle_cmds` scope for stronger protection.
Omit `vehicle_charging_cmds` as well to restrict charging commands.

This works with Fleet, signed Fleet, Bluetooth, Teslemetry and Tessie vehicles.
The flag applies to that object for its lifetime. Other objects for the same
VIN remain independent.

```python
monitor = api.vehicles.createFleet(vin, read_only=True)
controller = api.vehicles.createFleet(vin)
state = await monitor.vehicle_data_cached()
```

Commands, explicit wake requests, pairing and configuration changes raise
`tesla_fleet_api.exceptions.ReadOnlyError` before transmission. Reads remain
available, including live queries.
Signed and Bluetooth reads still require the usual keys where applicable.

Keep the returned references when using both modes. `api.vehicles[vin]` holds
the most recently created object. For a read-only `VehicleRouter`, create
**every backend** with `read_only=True`. The router can skip a backend that
is unhealthy or lacks the requested method. `router.read_only` is true only
when every backend is read-only.

### Fleet API for Energy Sites

The `EnergySites` class provides methods to interact with the Fleet API for energy sites. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import TeslaFleetApi
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )

        try:
            energy_sites = await api.energySites.list()
            print(energy_sites)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

For more detailed examples, see [Fleet API for Energy Sites](docs/fleet_api_energy_sites.md).

To pair an energy gateway's RSA key over the cloud and compose the resulting
signed local LAN control (via `tesla_fleet_api.tesla.powerwall`) with a
cloud fallback through `EnergySiteRouter`, see [Energy: Local
Control](docs/energy_local_control.md).

### Fleet API with Signed Vehicle Commands

The `VehicleSigned` class provides methods to interact with the Fleet API using signed vehicle commands. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import TeslaFleetApi
from tesla_fleet_api.tesla.vehicle.signed import VehicleSigned
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )

        try:
            vehicle = VehicleSigned(api, "<vin>")
            data = await vehicle.wake_up()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

For more detailed examples, see [Fleet API with Signed Vehicle Commands](docs/fleet_api_signed_commands.md).

### Bluetooth for Vehicles

The `TeslaBluetooth` class provides methods to interact with Tesla vehicles using Bluetooth. Here's a basic example:

```python
import asyncio
from bleak import BleakScanner
from tesla_fleet_api import TeslaBluetooth

async def main():
    scanner = BleakScanner()
    devices = await scanner.discover()
    for device in devices:
        if TeslaBluetooth().valid_name(device.name):
            print(f"Found Tesla vehicle: {device.name}")

asyncio.run(main())
```

For more detailed examples, see [Bluetooth for Vehicles](docs/bluetooth_vehicles.md).

`get_private_key(path)` loads an existing EC private key or creates a new
unencrypted PEM key file, and `get_rsa_private_key(path)` does the same for an
RSA key. Newly created key files are created owner-readable and
owner-writable only (`0600`) from the start, with no write-then-chmod window,
and concurrent creators fall back to reading the file that won the create
race. If an existing key file can't be read, isn't valid PEM, is
password-encrypted, or is the wrong key type, both raise `PrivateKeyError`
(a `LibraryError`, not a `TeslaFleetError` - it's a local key-file failure,
not an upstream Fleet API error) with a `reason` of `"unreadable"`,
`"malformed"`, `"encrypted"`, or `"wrong_type"`.

`VehicleBluetooth` keeps a held BLE connection alive during idle periods by
default with a passive GATT read about every 20 seconds. Pass
`keepalive_interval=None` (or `0`) when creating the vehicle to disable it;
leaving it enabled can keep an already-awake car awake longer, so disconnect or
disable keepalive when vehicle sleep is preferred.

BLE connect/notify failures, and GATT writes rejected before backend I/O, raise
`BluetoothTransportError`, a `TeslaFleetError` subclass, with the original
transport exception chained as `__cause__` when available. A GATT write that
entered backend I/O and then failed or timed out is delivery-ambiguous and
raises `BluetoothTimeout`/`BluetoothUnconfirmedCommand` instead. Mutating BLE
commands use a confirmation ladder controlled by `confirmation` (`"ack"` by
default) and `raise_unconfirmed` (`False` by default): an inconclusive lost
acknowledgement normally resolves as best-effort success unless you opt in to
`BluetoothUnconfirmedCommand`, while a command proven not to have applied raises
`BluetoothCommandFailed`. Charge-port opening under `confirmation="verify"`
requires physical latch/flap confirmation even after an acknowledgement. An
unresolved result raises `BluetoothUnconfirmedCommand` regardless of
`raise_unconfirmed`, preventing cloud replay. See
[Bluetooth for Vehicles](docs/bluetooth_vehicles.md) for the full ladder.
Catch `TeslaFleetError` to handle Bluetooth transport
failures (including `bleak.exc.BleakError` and builtin `TimeoutError` from
ESPHome proxies) and response-wait timeouts through the same library error
hierarchy.

`VehicleBluetooth` can also register persistent BLE broadcast listeners for
unsolicited VCSEC `VehicleStatus` updates. Use typed `listen_*` helpers for the
decoded vehicle-status fields, or `listen_broadcast(domain, callback)` for raw
per-domain broadcast messages. Use `listen_connection_status(callback)` for
`True`/`False` BLE session transition notifications. See
[Bluetooth for Vehicles](docs/bluetooth_vehicles.md#connection-status-events)
for the connection-event contract.

### Routing and Failover

The `Router` class composes an ordered list of two-or-more backends that share a common method surface and dispatches each method call down the chain, automatically failing over when a backend could not reach the device. `EnergySiteRouter` is a thin entity-specific subclass. `VehicleRouter` also runs every routed call, and every Bluetooth read it is given (on each wake, and whenever a coordinator requests a refresh while the car is awake), one at a time per car; see [Command and Read Queue](docs/bluetooth_vehicles.md#command-and-read-queue-vehiclerouter). A common setup is a local `VehicleBluetooth` primary with a cloud fallback (e.g. a `TeslemetryVehicle`), so commands go over Bluetooth when the vehicle is reachable and route to the cloud otherwise:

```python
import asyncio
import aiohttp
from tesla_fleet_api import TeslaBluetooth, Teslemetry
from tesla_fleet_api.router import VehicleRouter
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        # Primary: local Bluetooth
        tesla_bluetooth = TeslaBluetooth()
        await tesla_bluetooth.get_private_key("path/to/private_key.pem")
        primary = tesla_bluetooth.vehicles.create("<vin>", confirmation="verify")

        # Secondary (fallback): Teslemetry cloud
        teslemetry = Teslemetry(access_token="<access_token>", session=session)
        secondary = teslemetry.vehicles.create("<vin>")

        vehicle = VehicleRouter(primary, secondary)

        try:
            await vehicle.wake_up()
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

The constructor is `Router(primary, secondary, *more_backends, health=None, on_result=None)`; the two-argument form shown above is fully backward compatible, and any number of extra backends may follow to extend the chain. Each call is tried on the first backend that has the method and, on a failure that is safe to fail over, retried on the next backend that has it, returning the first success (raising the last error only if every applicable backend fails over). Non-callable attributes (e.g. `vin`) resolve to the first backend that has them.

By default the router fails over only on failures in the backend's own path, listed in `tesla_fleet_api.router.FAILOVER_SAFE_ERRORS` and checked by `is_failover_safe(exc)`: the backend could not reach the device or got no answer (connection refused or reset, DNS, TLS, timeouts, `BleakError`, `BluetoothTransportError`, plain `BluetoothTimeout`, `VehicleOffline`), a transient server error (429, 500, 502, 503, 504, `EnergyGatewayUnreachable`), a failure of that backend's own key, token, subscription or size limit (for example a vehicle rejecting the BLE key, or `SignedCommandRequired`), `BluetoothCommandFailed`, or `NotImplementedError`. Any other exception, typically the device answering and rejecting the command, propagates without trying later backends, because the next backend reaches the same device and gets the same answer. `BluetoothUnconfirmedCommand` never fails over.

A backend library that tesla-fleet-api does not import can classify its own exceptions with a `failover_safe` class attribute: `True` marks a transport-level error safe to fail over, and `False` stops failover for an error that would otherwise match (for example an `OSError` subclass that means the device rejected the command). The local Powerwall exceptions in `tesla_fleet_api.tesla.powerwall` use it too: `PowerwallConnectionError`, `PowerwallRateLimitError`, `PowerwallAuthenticationError` and `PowerwallCertificateError` set `failover_safe = True`.

The router attempts the primary with no up-front probe. You can also pass an explicit `health` check — a `bool`, a sync callable, or an async callable returning `bool` — to decide up front whether to route to the primary or skip straight to the rest of the chain. The health check gates **only the primary** (the first backend); later backends are reached purely through per-command failover.

You can also pass `on_result` — a sync or async callable `(exception, backend, method_name) -> bool` — to hook into every dispatched call's outcome, success or failure. On a backend exception during failover (every one except `BluetoothUnconfirmedCommand`) its return replaces the default policy: `True` continues to the next backend, and `False` stops and re-raises that exception immediately. Return `is_failover_safe(exception)` to keep the default policy while adding side effects. On a successful call it's called the same way with `exception=None` and its return value ignored — the only hook available to observe a dispatch succeeding, e.g. to clear a repair a prior failure raised. For example, treating a BLE key rejection as terminal instead of falling over to the cloud, and clearing the repair once a command succeeds again:

```python
from tesla_fleet_api.exceptions import is_key_rejected
from tesla_fleet_api.router import is_failover_safe

def on_result(exc, backend, method_name):
    if exc is None:
        clear_repair(backend)  # a dispatched call just succeeded
        return True
    if is_key_rejected(exc):
        raise_repair(backend)  # your own repair/notification logic
        return False  # don't send this command to the cloud too
    return is_failover_safe(exc)  # keep the default policy

vehicle = VehicleRouter(primary, secondary, on_result=on_result)
```

`tesla_fleet_api.exceptions.is_key_rejected(exc)` reports whether a fault means the vehicle didn't recognize our signing key as paired/authorized (e.g. `NotOnWhitelistFault`), as opposed to any other signed-command fault.

`EnergySiteRouter` follows the same pattern for energy sites, pairing a duck-typed local `EnergySite`-shaped object (e.g. `PowerwallEnergySite` from `tesla_fleet_api.tesla.powerwall`) with a cloud `TeslemetryEnergySite` fallback:

```python
from tesla_fleet_api.router import EnergySiteRouter

router = EnergySiteRouter(local_energysite, teslemetry_energysite)
await router.operation(...)  # local first, cloud on failure
```

`Router`, `VehicleRouter`, and `EnergySiteRouter` are all importable from `tesla_fleet_api.router` (and, for backward compatibility, from `tesla_fleet_api.tesla`).

Enable `DEBUG` logging for `tesla_fleet_api` to see which backend served a routed call and why failover happened.

> **Warning:** Because a call that fails over is replayed on the next backend, a non-idempotent command (e.g. `honk_horn`, `actuate_trunk`, `door_unlock`, `charge_start`) that fails _mid-flight_ — after a backend may have already partially applied it — can be **double-executed** (or executed more than once across a longer chain) when it is retried on the next backend. This is a deliberate tradeoff of per-command failover. `BluetoothUnconfirmedCommand` is the exception: it propagates without failover because the BLE command may already have executed. When the primary is `VehicleBluetooth`, pass `confirmation="verify"` to resolve supported mutating command timeouts by state before they reach the router, and set `raise_unconfirmed=True` when callers must see still-ambiguous outcomes instead of the default best-effort success; callers needing exactly-once semantics for other commands should gate dispatch with an explicit `health` check or call the underlying backends directly.
>
> Dispatch is implemented via `__getattr__`, which does not proxy dunder methods, so `async with Router(...)` does **not** manage a backend's BLE connection lifecycle (`__aenter__`/`__aexit__`). Commands still auto-connect on send; for explicit connect/disconnect reach through `router.primary` (or `router.backends`).

### Debug Logging

Enable the `tesla_fleet_api` logger at `DEBUG` to see each command's command
name, transport/backend, and result. In standalone scripts, configure a handler
first:

```python
import logging

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("tesla_fleet_api").setLevel(logging.DEBUG)
```

Command log lines use `transport=bluetooth`, `fleet`, `teslemetry`, or `tessie`.
Routers also emit `backend=<ClassName>` lines for each backend tried, except a local Powerwall in an `EnergySiteRouter`, which logs `transport=lan`. See
[Bluetooth for Vehicles](docs/bluetooth_vehicles.md#troubleshooting-enable-debug-logging)
for examples and the signed-command naming details.
REST responses that are valid JSON but not objects, such as `null`, lists, or
scalars, are returned unchanged and log as `result=success`.

PINs, passwords and tokens are logged as `[redacted]`. Everything else in a
request and its response, including VINs and locations, is logged as sent.

### Teslemetry

The `Teslemetry` class provides methods to interact with the Teslemetry service. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import Teslemetry
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = Teslemetry(
            access_token="<access_token>",
            session=session,
        )

        try:
            data = await api.vehicles.list()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

For more detailed examples, see [Teslemetry](docs/teslemetry.md).

To set up Charge on Solar by hand, see [Charge on Solar](docs/charge_on_solar.md).

### Tessie

The `Tessie` class provides methods to interact with the Tessie service. Here's a basic example:

```python
import asyncio
import aiohttp
from tesla_fleet_api import Tessie
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = Tessie(
            access_token="<access_token>",
            session=session,
        )

        try:
            data = await api.vehicles.list()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

For more detailed examples, see [Tessie](docs/tessie.md).

[![Greptile: The War on Bugs](https://www.greptile.com/badge.svg)](https://www.greptile.com/?utm_source=oss_badge&utm_medium=readme&utm_campaign=greptile_for_open_source)
