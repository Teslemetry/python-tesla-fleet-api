# Teslemetry

Teslemetry is a service that provides additional telemetry data for Tesla vehicles. This document provides detailed examples of how to use the Teslemetry class in the Tesla Fleet API library.

## Initialization

To use the Teslemetry class, you need to initialize it with an aiohttp ClientSession and an access token.

```python
import asyncio
import aiohttp
from tesla_fleet_api import Teslemetry

async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

asyncio.run(main())
```

## Troubleshooting: Debug Logging

Enable the `tesla_fleet_api` logger at `DEBUG` to log each Teslemetry request's
final path segment, `transport=teslemetry`, and result:

```python
import logging

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("tesla_fleet_api").setLevel(logging.DEBUG)
```

Responses that are valid JSON but not objects, such as `null`, lists, or
scalars, are returned unchanged and log as `result=success`.

PINs, passwords and tokens are logged as `[redacted]`. Everything else in a
request and its response, including VINs and locations, is logged as sent.

## Ping

The `ping` method sends a ping request to the Teslemetry server.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.ping()
        print(response)

asyncio.run(main())
```

## Test API Authentication

The `test` method tests the API authentication.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.test()
        print(response)

asyncio.run(main())
```

## Get User Data

The `userdata` method retrieves user data.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.userdata()
        print(response)

asyncio.run(main())
```

## Get Metadata

The `metadata` method retrieves user metadata, including scopes.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.metadata()
        print(response)

asyncio.run(main())
```

## Get Scopes

The `scopes` method retrieves user scopes.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.scopes()
        print(response)

asyncio.run(main())
```

## Find What a Connection May Not Do

A person can limit what an app may do when they connect it to Teslemetry. A
request outside those limits raises `InsufficientScope`, a kind of `Forbidden`.

`missing_scopes` names what is off before you send anything. Give it:

- the scopes your app asked for
- the scopes from `teslemetry.scopes()`
- `scope` from the OAuth token answer, or `None` if the answer had none

```python
from tesla_fleet_api.const import Scope
from tesla_fleet_api.teslemetry import missing_scopes

missing = missing_scopes(
    [Scope.VEHICLE_DEVICE_DATA, Scope.VEHICLE_CMDS, Scope.ENERGY_CMDS],
    await teslemetry.scopes(),
    token.get("scope"),
)
if Scope.VEHICLE_CMDS in missing or Scope.VEHICLE_CMDS_CLIMATE in missing:
    print("Climate commands are off for this connection")
```

Save `scope` with the token. An answer without `scope` means the connection has
no limits.

If your app asked for `vehicle_cmds` and only some kinds of command are off, each
is named alone, such as `vehicle_cmds:climate`. `vehicle_cmds` itself is named
only when every kind is off, so check for both.

Vehicle commands are checked against the token's limits only: if `vehicle_cmds`
was declined at Tesla, it is absent from `teslemetry.scopes()` but not named here.

## Server-Side Polling

The `server_side_polling` method gets or sets the server-side polling mode for a vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        # Get the current server-side polling mode
        response = await teslemetry.server_side_polling(vin)
        print(response)

        # Enable server-side polling
        response = await teslemetry.server_side_polling(vin, value=True)
        print(response)

        # Disable server-side polling
        response = await teslemetry.server_side_polling(vin, value=False)
        print(response)

asyncio.run(main())
```

## Force Vehicle Data Refresh

The `vehicle_data_refresh` method forces a refresh of the vehicle data.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        response = await teslemetry.vehicle_data_refresh(vin)
        print(response)

asyncio.run(main())
```

## Get Streaming Fields

The `fields` method retrieves streaming field parameters and metadata.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.fields()
        print(response)

asyncio.run(main())
```

## Get Vehicle Configuration

The `vehicle_config` method retrieves the saved vehicle configuration for a specific vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        response = await teslemetry.vehicle_config(vin)
        print(response)

asyncio.run(main())
```

## Get Streaming Configuration

The `streaming_config` method retrieves the streaming configuration for a specific vehicle, including certificate, hostname, port, and configurable telemetry fields.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        response = await teslemetry.streaming_config(vin)
        print(response)

asyncio.run(main())
```

## Stop Streaming

The `stop_streaming` method stops streaming data from a specific vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        response = await teslemetry.stop_streaming(vin)
        print(response)

asyncio.run(main())
```

## Modify Streaming Configuration

The `modify_streaming_config` method modifies the streaming configuration for a specific vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        # Configure specific fields to stream
        fields = {
            "BatteryLevel": {
                "interval_seconds": 60,
                "minimum_delta": 0.1
            },
            "VehicleSpeed": {
                "interval_seconds": 30,
                "minimum_delta": 0.5
            }
        }

        response = await teslemetry.modify_streaming_config(vin, fields)
        print(response)

asyncio.run(main())
```

## Create Streaming Configuration

The `create_streaming_config` method creates or updates the streaming configuration for a specific vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vin = "<vin>"

        # Configure fields to stream
        fields = {
            "BatteryLevel": {
                "interval_seconds": 60
            },
            "Location": {
                "interval_seconds": 120
            }
        }

        response = await teslemetry.create_streaming_config(vin, fields)
        print(response)

asyncio.run(main())
```

## Vehicle Custom Commands

### Clear PIN to Drive

The `clear_pin_to_drive` method deactivates PIN to Drive on the vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        # Clear PIN to Drive with your 4-digit PIN
        response = await vehicle.clear_pin_to_drive("1234")
        print(response)

asyncio.run(main())
```

### Remove All Impermanent Keys

The `remove_key` method removes all impermanent keys from the vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.remove_key()
        print(response)

asyncio.run(main())
```

### Ping Vehicle

The `ping` method performs a no-op on the vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.ping()
        print(response)

asyncio.run(main())
```

### Data Refresh

The `data_refresh` method forces a refresh of the vehicle data.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.data_refresh()
        print(response)

asyncio.run(main())
```

### Closure Control

The `closure` method opens, closes, moves, or stops vehicle closures (doors, trunks, charge port, tonneau).

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )
        from tesla_fleet_api.const import ClosureState

        vehicle = teslemetry.vehicles.create("<vin>")

        # Open the front trunk
        response = await vehicle.closure(front_trunk=ClosureState.OPEN)
        print(response)

        # Close all doors
        response = await vehicle.closure(
            front_driver_door=ClosureState.CLOSE,
            front_passenger_door=ClosureState.CLOSE,
            rear_driver_door=ClosureState.CLOSE,
            rear_passenger_door=ClosureState.CLOSE,
        )
        print(response)

asyncio.run(main())
```

### Seat Heater

The `seat_heater` method sets multiple seat heaters at once.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )
        from tesla_fleet_api.const import SeatHeaterLevel

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.seat_heater(
            front_left=SeatHeaterLevel.HIGH,
            front_right=SeatHeaterLevel.HIGH,
        )
        print(response)

asyncio.run(main())
```

### Charge on Solar

The `charge_on_solar` method enables or disables charging on solar and sets charge limits.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.charge_on_solar(
            enabled=True,
            lower_charge_limit=20,
            upper_charge_limit=80,
        )
        print(response)

asyncio.run(main())
```

### Dashcam Save

The `dashcam_save` method saves the last 10 minutes of dashcam footage.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.dashcam_save()
        print(response)

asyncio.run(main())
```

### Play Video

The `play_video` method plays a supported video URL in the vehicle.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.play_video(url="https://www.youtube.com/watch?v=example")
        print(response)

asyncio.run(main())
```

### Light Show

The `start_light_show` and `stop_light_show` methods control vehicle light shows.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.start_light_show(show_index=0)
        print(response)

        response = await vehicle.stop_light_show()
        print(response)

asyncio.run(main())
```

### Manual Battery Preconditioning

The `manual_preconditioning_start` and `manual_preconditioning_stop` methods start and stop warming the battery for fast charging. They need firmware 2026.44 or later and are not yet confirmed on a live vehicle. A vehicle that refuses answers `result` false with its reason, such as `START_MANUAL_PRECON_low_battery` or `STOP_MANUAL_PRECON_not_preconditioning`.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        vehicle = teslemetry.vehicles.create("<vin>")

        response = await vehicle.manual_preconditioning_start()
        print(response)

        response = await vehicle.manual_preconditioning_stop()
        print(response)

asyncio.run(main())
```

## Energy Site Authorized Clients

Teslemetry energy sites support the same raw `list_authorized_clients` command
as Fleet API energy sites, plus a typed `find_authorized_clients` helper for
consumers that need to inspect the client list. The helper returns an
`AuthorizedClients` result. Tesla has not published a schema for this pairing
endpoint, so the typed helper only unwraps the confirmed envelope shape - the
client list may arrive under either the `authorized_clients` key or the
`clients` key (the latter observed live from Tesla Release 953) - and models
the confirmed `public_key`, `state`, `roles`, and `verification` fields;
`clients` is always a list. `state`, each role, and verification are typed as
`AuthorizedClientState`, `AuthorizationRole`, and
`AuthorizedVerificationType`, while unknown values are preserved. Only an explicitly empty list
under either accepted key parses to `clients == []`; a null response body or
an unrecognized response shape raises
`tesla_fleet_api.exceptions.InvalidResponse` instead, so malformed data is
never mistaken for "no authorized clients". The raw response is still
available on `raw` for anything not modeled.

The parsing itself lives in the module-level
`tesla_fleet_api.teslemetry.energysite.parse_authorized_clients` function,
which other callers (e.g. a local/LAN client using the same envelope shape)
can reuse directly to get the same `AuthorizedClients` result. For the
unparsed response, use `list_authorized_clients()`.

`remove_authorized_client(public_key)` accepts raw DER bytes or an already
base64-encoded key string. Removal requires no physical presence proof, so any
paired key can revoke every other key, including the owner's.

These cloud helpers report the gateway's registered-client state as returned
by the Teslemetry API. `wait_until_paired()` provides the bounded polling flow
and can optionally confirm the cloud state with a signed LAN read; see
[Energy: Local Control](energy_local_control.md).

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        energy_site = teslemetry.energySites.create(12345)

        result = await energy_site.find_authorized_clients()
        for client in result.clients:
            print(client.public_key, client.state, client.roles, client.verification)

        # The untyped response is still available when callers need the exact
        # Teslemetry payload.
        raw = await energy_site.list_authorized_clients()
        print(raw)

asyncio.run(main())
```

## Energy Site Gateway Address

Teslemetry energy sites expose the raw `get_networking_status` command, plus
a typed `find_gateway_address` helper that discovers the gateway's LAN IPv4
address - for example to pre-fill the host for the signed local control path
shown in [Energy: Local Control](energy_local_control.md). The `ipv4_config`
fields in a `networking_status` response have been observed as either raw
big-endian uint32 integers or dotted-quad strings; the helper decodes either
form and selects an interface for you. Only the `eth` and `wifi` interfaces
are considered (never `gsm` -
cellular is not a LAN path). Pass the caller's own IPv4 networks to prefer an
address inside one of them; otherwise ethernet is preferred over Wi-Fi. An
address in `192.168.90.0/24` (the Powerwall's own hotspot and inter-Powerwall
network) is returned only when there is no other, unless one of the networks you
pass is `192.168.90.0/24` or a part of it. A wider network that merely contains
the range, such as `192.168.0.0/16`, does not count. `active_route` is ignored,
because Tesla has reported it on an unreachable `192.168.90.x` ethernet
address. A null response body or an
unrecognized response shape raises
`tesla_fleet_api.exceptions.InvalidResponse`, so malformed data is never
mistaken for "no address". A well-formed response where no interface yields an
address returns `None`.

To tell whether the returned address is on the internal network, check it
against `POWERWALL_INTERNAL_NETWORK`. Such an address works only for a caller
with a route into that network, and the Powerwall may be off the home network.

```python
from ipaddress import IPv4Address, IPv4Network

from tesla_fleet_api.teslemetry import POWERWALL_INTERNAL_NETWORK


async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        energy_site = teslemetry.energySites.create(12345)

        address = await energy_site.find_gateway_address(
            [IPv4Network("192.168.1.0/24")]
        )
        print(address)  # e.g. "192.168.1.138", or None
        if address and IPv4Address(address) in POWERWALL_INTERNAL_NETWORK:
            print("The Powerwall may be off the home network")

        # The untyped response is still available when callers need the exact
        # Teslemetry payload.
        raw = await energy_site.get_networking_status()
        print(raw)

asyncio.run(main())
```

## Energy Site Device Commands

Without a signing key, Teslemetry energy sites send each energy device command to its own Teslemetry
custom route under `/api/1/energy_sites/{id}/command/`. They never send the
Fleet API `grpc_command` body, which Teslemetry rejects. Teslemetry returns the
gateway reply already unwrapped, as `{"response": {...}}`, not Tesla's raw
envelope. `get_cellular_info()`, `check_for_update()`,
`check_for_update_urgency()`, `check_internet()`, `get_backup_events()` and
`get_teg_config()` are signed by Teslemetry, so Teslemetry's key must be
verified on the gateway; otherwise the route returns 409
`energy_site_not_paired` and the method raises
`tesla_fleet_api.exceptions.EnergySiteNotPaired`. Any other 409 raises its base
class, `Conflict`. If the site was created with a signing `private_key`
and `din`, every method below except the pre-pairing reads
`get_system_info()`, `raw_networking_status()` and
`get_signed_commands_public_key()` signs with that key and goes through
Teslemetry's `device_command` route instead. The pre-pairing reads always use
their route. See
[Fleet API for Energy Sites](fleet_api_energy_sites.md#client-signed-device-commands).

| Method | Route |
|--------|-------|
| `get_system_info()` | `GET .../command/system_info` |
| `raw_networking_status()` | `GET .../command/networking_status` |
| `wifi_scan()` | `GET .../command/wifi_scan` |
| `get_device_cert()` | `GET .../command/device_cert` |
| `get_cellular_info()` | `GET .../command/cellular_info` |
| `check_for_update()` | `GET .../command/check_for_update` |
| `check_for_update_urgency()` | `GET .../command/check_for_update_urgency` |
| `check_internet()` | `GET .../command/check_internet` |
| `set_local_site_config(params)` | `POST .../command/set_local_site_config` |
| `get_signed_commands_public_key()` | `GET .../command/signed_commands_public_key` |
| `get_backup_events()` | `GET .../command/backup_events` |
| `schedule_backup_event(...)` | `POST .../command/schedule_backup_event` |
| `cancel_backup_event()` | `POST .../command/cancel_backup_event` |
| `get_teg_config()` | `GET .../command/config` |
| `get_config_json()` | `GET .../command/config_json` |
| `set_config_json(...)`, `set_export_limit(kilowatts)`, `set_import_limit(kilowatts)`, `set_on_grid_solar_curtailment(enabled)` | `POST .../command/config_json` |

`get_config_json()` and `set_config_json()` are also signed by Teslemetry. `set_config_json(min_site_meter_power_ac=None, max_site_meter_power_ac=None, on_grid_solar_curtailment_enabled=None)` posts only the settings given and answers the values the gateway stores plus `applied`. See
[Fleet API for Energy Sites](fleet_api_energy_sites.md#available-commands) for units and limits.

## Energy Site Battery Dispatch

Teslemetry energy sites send `dispatch_battery_power(power_watts,
duration_seconds)` and `resume_battery_operation()` through the Teslemetry
custom routes `POST /api/1/energy_sites/{id}/command/dispatch_battery_power`
and `POST /api/1/energy_sites/{id}/command/resume_battery_operation`.
`power_watts` is battery power in watts: positive discharges, negative
charges. `duration_seconds` is an integer from 1 to 86400. The library raises
`ValueError` before any request on other values. If the site was created with
a signing `private_key` and `din`, both methods sign the command with that key
and go through Teslemetry's `device_command` route instead. Without a key,
Teslemetry signs the command with its own key, which must be `VERIFIED` on the
gateway; otherwise the route answers 409 and the method raises
`EnergySiteNotPaired`. See
[Fleet API for Energy Sites](fleet_api_energy_sites.md#client-signed-device-commands).

```python
# rsa_key is VERIFIED on the gateway; gateway_id is the site's gateway DIN.
energy_site = teslemetry.energySites.create(12345, private_key=rsa_key, din=gateway_id)
await energy_site.dispatch_battery_power(power_watts=5000, duration_seconds=60)
await energy_site.resume_battery_operation()
```

## Migrate to OAuth

The `migrate_to_oauth` method migrates from an access token to OAuth.

```python
async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        response = await teslemetry.migrate_to_oauth(client_id="homeassistant")
        print(response)

asyncio.run(main())
```

## OAuth Dynamic Client Registration

Teslemetry supports OAuth 2.0 Dynamic Client Registration
([RFC 7591](https://www.rfc-editor.org/rfc/rfc7591)) so each installation can
register its own `client_id` instead of every client sharing one hardcoded
value. `register_client` is a standalone helper - it needs only an
`aiohttp.ClientSession`, not a `Teslemetry` instance, since no `client_id` or
access token exists yet at registration time. It always registers a new
client; callers are responsible for persisting the returned `client_id` and
skipping registration on subsequent runs.

It raises `tesla_fleet_api.exceptions.TeslemetryRegistrationError` if the
registration endpoint can't be reached, the response isn't valid JSON, or the
response doesn't contain a usable `client_id`.

```python
import aiohttp
from tesla_fleet_api import register_client
from tesla_fleet_api.exceptions import TeslemetryRegistrationError

async def main():
    async with aiohttp.ClientSession() as session:
        try:
            registration = await register_client(
                session,
                client_name="Home Assistant",
                software_id="home-assistant",
                software_version="2026.1.0",
            )
        except TeslemetryRegistrationError as e:
            print(e)
            return

        print(registration.client_id)

asyncio.run(main())
```

## Teslemetry for Business: Consented Products

`TeslemetryBusiness` calls the Teslemetry for Business api (`https://api.teslemetry.pro`) with a business token. Its `products` method returns one page of the vehicles and energy sites customers have consented to share with the business, optionally filtered by `type`, `ref` and `since`. Pass the page's `next_cursor` as `cursor` to get the next page; it is `None` on the last page.

```python
import aiohttp
from tesla_fleet_api.teslemetry import TeslemetryBusiness

async def main():
    async with aiohttp.ClientSession() as session:
        business = TeslemetryBusiness(session, access_token="<business_token>")

        cursor = None
        while True:
            page = await business.products(limit=200, cursor=cursor)
            for product in page["response"]:
                print(product["type"], product.get("vin") or product.get("energy_site_id"))
            cursor = page["next_cursor"]
            if cursor is None:
                break

asyncio.run(main())
```

## Supercharger Charging History

`charging.sessions_history()` reads every page of `/api/1/dx/charging/history`
as frozen `ChargingSession`, `ChargingFee`, and `ChargingInvoice` dataclasses;
use `charging.history()` for the raw single-page payload. It requires the
`vehicle_charging_cmds` scope (and `vehicle_device_data` on scope-limited
Teslemetry tokens). Without `vin`, it returns history for the whole account.

- Pages start at `pageNo=1` with `page_size=50` (the maximum Tesla accepts)
  and omit `sortBy`/`sortOrder`, which Tesla rejects or ignores.
- Sessions are deduplicated by `session_id` and returned newest first.
- If only `start` or only `end` is supplied, the other bound is filled in
  automatically, because Tesla ignores single-sided date filters.
- Both bare `{"data": [...], "totalResults": n}` and `{"response": ...}`
  envelopes are accepted; any unrecognized shape or null body raises
  `tesla_fleet_api.exceptions.InvalidResponse`.
- If any page fails, the whole call fails rather than returning partial data.
- `session.energy` sums `usage_base` across `CHARGING` fees billed in `kwh`
  (tier usage figures are not added because they repeat part of `usage_base`),
  and returns `None` when a session is billed by the minute or has no kWh fee.
- `session.costs` sums tax-inclusive `total_due` per currency code without
  combining different currencies; it returns `{currency: 0.0}` for a free
  session and `{}` when no fees are present yet.

```python
import asyncio
from datetime import UTC, datetime
import aiohttp
from tesla_fleet_api import Teslemetry

async def main():
    async with aiohttp.ClientSession() as session:
        teslemetry = Teslemetry(
            session=session,
            access_token="<access_token>",
        )

        sessions = await teslemetry.charging.sessions_history(
            start=datetime(2025, 1, 1, tzinfo=UTC),
        )
        for item in sessions:
            print(item.vin, item.site_location_name, item.energy, item.costs)

asyncio.run(main())
```
