# Fleet API for Energy Sites

This document provides detailed examples for using the Fleet API for energy sites.

## Create an Energy Site

The `TeslaFleetApi` class provides methods to interact with the Fleet API for energy sites. First, create an `EnergySite` instance using the energy site ID (which can be found via `api.products()`):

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
            energy_site = api.energySites.create(12345)
            data = await energy_site.site_info()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Troubleshooting: Debug Logging

Enable the `tesla_fleet_api` logger at `DEBUG` to log each Fleet API request's
final path segment, `transport=fleet`, and result:

```python
import logging

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("tesla_fleet_api").setLevel(logging.DEBUG)
```

Responses that are valid JSON but not objects, such as `null`, lists, or
scalars, are returned unchanged and log as `result=success`.

PINs, passwords and tokens are logged as `[redacted]`. Everything else in a
request and its response, including VINs and locations, is logged as sent.

## Backup Reserve

You can adjust the backup reserve for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            backup_reserve_response = await energy_site.backup(backup_reserve_percent=20)
            print(backup_reserve_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Backup History

You can get the backup (off-grid) event history of a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            backup_history_response = await energy_site.backup_history(period="day")
            print(backup_history_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Charge History

You can get the charging history of a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            charge_history_response = await energy_site.charge_history(start_date="2022-01-01", end_date="2022-01-31")
            print(charge_history_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Energy History

You can get the energy measurements of a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            energy_history_response = await energy_site.energy_history(period="day")
            print(energy_history_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Undocumented History Kinds

Tesla documents only the backup and energy histories. It also answers four other
kinds, which may change or be missing for a site. Each method takes the same
`period`, `start_date`, `end_date` and `time_zone` as `energy_history`:

| Method | Entries | Unit |
|--------|---------|------|
| `self_consumption_history()` | `solar`, `battery`: share of the home's energy use each supplied | Whole percent |
| `power_history()` | `solar_power`, `battery_power`, `grid_power`, `grid_services_power`, `generator_power` | Watts |
| `soe_history()` | `soe`: battery state of energy | Percent |
| `savings_history()` | `value`: Tesla's estimate from the customer's rate plan; `cost`: meaning unknown | Money for `value`, with no currency named |

Every entry also has a `timestamp`. The first three return their entries in
`response.time_series`. `savings_history()` returns `response` as the list itself,
with a `count` beside it:

```python
power = await energy_site.power_history(period="day")
for entry in power["response"]["time_series"]:
    print(entry["timestamp"], entry["solar_power"])

savings = await energy_site.savings_history(period="day")
for entry in savings["response"]:
    print(entry["timestamp"], entry["value"])
```

## Grid Import/Export

You can allow or disallow charging from the grid and exporting energy to the grid for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            grid_import_export_response = await energy_site.grid_import_export(disallow_charge_from_grid_with_solar_installed=True)
            print(grid_import_export_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Live Status

You can get the live status of a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            live_status_response = await energy_site.live_status()
            print(live_status_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Backup Time, Charger, Status and Tariff Reads

Four more reads take no arguments:

| Method | Returns |
| --- | --- |
| `backup_time_remaining()` | Estimated hours the home could run on battery if the grid went down. 42 means there is no load. |
| `charger_live_status()` | Live charging state and power, in watts, for Wall Connectors and Wall Boxes. |
| `site_status()` | Summary of battery percent, battery power in watts, site name, and whether Storm Watch is on. |
| `tariff_rate()` | The configured rate tariff: utility, plan name, currency, time-of-use periods, and buy and sell prices. |

```python
backup_time = await energy_site.backup_time_remaining()
chargers = await energy_site.charger_live_status()
status = await energy_site.site_status()
tariff = await energy_site.tariff_rate()
```

- `backup_time_remaining()` raises `VehicleOffline` (HTTP 408) when the site is offline.
- `tariff_rate()` returns `None` for a Tesla Electric site, and raises
  `InvalidRequest` (HTTP 400) for a site without a Powerwall Gateway.

## Off-Grid Vehicle Charging Reserve

You can adjust the off-grid vehicle charging backup reserve for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            off_grid_vehicle_charging_reserve_response = await energy_site.off_grid_vehicle_charging_reserve(off_grid_vehicle_charging_reserve_percent=10)
            print(off_grid_vehicle_charging_reserve_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Operation Mode

You can set the operation mode for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            operation_mode_response = await energy_site.operation(default_real_mode="self_consumption")
            print(operation_mode_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Site Info

You can get information about a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            site_info_response = await energy_site.site_info()
            print(site_info_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Storm Mode

You can update the storm watch participation for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            storm_mode_response = await energy_site.storm_mode(enabled=True)
            print(storm_mode_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Time of Use Settings

You can update the time of use settings for a specific energy site using its ID:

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
            energy_site = api.energySites.create(12345)
            time_of_use_settings_response = await energy_site.time_of_use_settings(settings={})
            print(time_of_use_settings_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

The top-level `get_tariff_periods` helper resolves the current buy and sell
rates from a raw `tariff_content_v2` object without making any API calls.
`unwrap_tariff_v2` accepts the `site_info()` response envelope, the
`tou_settings` write envelope, or a bare tariff object:

```python
from datetime import datetime
from zoneinfo import ZoneInfo

from tesla_fleet_api import get_tariff_periods, unwrap_tariff_v2

site_info = await energy_site.site_info()
tariff = unwrap_tariff_v2(site_info)
site_timezone = ZoneInfo("<installation_time_zone from site_info>")
now = datetime.now(site_timezone)
resolution = get_tariff_periods(tariff, now, horizon_hours=24)
```

`now` must be timezone-aware and expressed in the site's local timezone because
the tariff object does not carry its own timezone. A naive `now` raises
`ValueError`. The result contains the current buy and sell rates, the current
period's start, the next change, the currency, and (when `horizon_hours` is
provided) a contiguous timeline of upcoming periods. Gaps in the buy schedule
are preserved as one merged `TariffPeriod` with both rates set to `None`; the
gap ends when the tariff resumes, or at the horizon deadline if it does not.
The helper returns `None` when no tariff season covers `now`. Missing rates
remain `None`, while a real zero price remains `0.0`.
Null or malformed inputs passed to `unwrap_tariff_v2` raise `InvalidResponse`.
This includes every accepted envelope or bare tariff object whose extracted
tariff lacks either `seasons` or `energy_charges`.

## Device Commands

Energy gateways (Powerwalls, etc.) support gRPC commands sent via `POST /api/1/energy_sites/{id}/command`. These are undocumented Tesla API endpoints that communicate directly with the gateway hardware. All device command methods require the `energy_cmds` scope.

Without a signing key these commands are sent unsigned. Tesla's cloud accepts an unsigned command only for the four pre-pairing reads (`get_system_info`, `get_networking_status`, `get_signed_commands_public_key`, `list_authorized_clients`). It answered HTTP 400 to every other unsigned command tested on a live Powerwall 3 (2026-10-29), including `dispatch_battery_power`, `resume_battery_operation` and `schedule_backup_event`, so those need a signing key (see below). The actuating `set_island_mode`/`go_off_grid`/`reconnect_grid` methods never send the unsigned command: without a signing key they raise `SignedCommandRequired` before any request. For registering a key and pairing it with a signed local LAN control path via `tesla_fleet_api.tesla.powerwall`, see [Energy: Local Control](energy_local_control.md).

### Client-signed device commands

Once an RSA key is `VERIFIED` on the gateway (`add_authorized_client`, then the breaker toggle), pass it with the gateway DIN (the energy site's `gateway_id` in `products()`) to sign commands through the cloud:

```python
site = api.energySites.create(energy_site_id, private_key=rsa_key, din=gateway_id)
await site.go_off_grid()
```

With a key, the site signs every device command except the four pre-pairing reads and posts it to the undocumented `POST /api/1/energy_sites/{id}/device_command`. Signed, every command tested on the live Powerwall 3 reached the gateway: `dispatch_battery_power` moved the battery, `resume_battery_operation` released it, and `schedule_backup_event`/`cancel_backup_event` added and removed the event.

| Method | With a signing key | Without a key |
|---|---|---|
| `get_system_info`, `raw_networking_status`, `get_networking_status`, `get_signed_commands_public_key`, `list_authorized_clients` | unsigned | unsigned |
| `set_island_mode`, `go_off_grid`, `reconnect_grid` | signed | raise `SignedCommandRequired` |
| `get_config_json`, `set_config_json`, `set_export_limit`, `set_import_limit`, `set_on_grid_solar_curtailment` | signed | raise `SignedCommandRequired` |
| every other device command | signed | unsigned (Tesla answers 400) |

The fleet REST routes (`backup`, `storm_mode`, `operation`, `grid_import_export` and the other non-device-command methods) are not device commands and never sign.

`None` means unsigned: there is no fallback to `api.rsa_private_key`. The signature expires after 30 seconds and has no counter, so the same bytes resent inside that window execute again; the library never retries a signed command. The reply is returned unchanged unless the gateway refused the command with `common.error_response` inside the HTTP 200: code 12 (UNIMPLEMENTED) then raises `InvalidCommand`, and any other code raises `DeviceUnexpectedResponse`. Both carry `{"code", "message"}` as `data`. `set_island_mode`, `go_off_grid` and `reconnect_grid` also raise `DeviceUnexpectedResponse` when the gateway refuses with a `REJECTED_*` result such as `REJECTED_LOW_ENERGY`, on the signed path and on Teslemetry's keyless route, with the result's number as `code` and its name as `message`, as the local `PowerwallClient` does. They take only `EnergyIslandMode.ON_GRID` (1) and `OFF_GRID` (6), and a bool or `None` as `force`; anything else raises `ValueError` before any request. An accepted reply still does not prove the contactor moved: read `island_status` from `live_status()` after each step.

On `Teslemetry`, a client key works the same way: every device command except the four pre-pairing reads is signed with that key and goes through Teslemetry's `device_command` route. `add_authorized_client()` with no `public_key` still calls Teslemetry's route, which registers Teslemetry's own key. Without a client key, `TeslemetryEnergySite` never raises `SignedCommandRequired`. It calls Teslemetry's routes instead (for example `POST command/set_island_mode`, `POST command/dispatch_battery_power`, `GET command/backup_events`, `GET command/config`), where Teslemetry signs with its own key. As of 2026-10-29 the `dispatch_battery_power`, `resume_battery_operation` and backup-event schedule/cancel routes still send unsigned and get Tesla's 400; a Teslemetry api change moves them to server signing. Teslemetry's key must be `VERIFIED` on the gateway, or a server-signed route answers 409 `energy_site_not_paired`, sends nothing, and the method raises `EnergySiteNotPaired`.

Use `list_authorized_clients()` only as a secondary, best-effort cloud check
while pairing a local key. The reliable verification is a successful signed
local read through the paired LAN client; the cloud list endpoint can return
an empty or `null` response even when it is not useful for proving local key
readiness.

`get_rsa_private_key(path)` loads an existing RSA private key for gateway
client registration or creates a new unencrypted PEM key file; see the
[README](../README.md#bluetooth-for-vehicles) for its create/load semantics
and the `PrivateKeyError` raised for an unusable existing key file.

### Available Commands

| Method | Category | Description |
|--------|----------|-------------|
| `get_system_info()` | Common | Firmware version, device type, part number, serial number, DIN |
| `get_networking_status()` | Common | WiFi, Ethernet, and cellular connectivity status |
| `wifi_scan()` | Common | Scan for available WiFi networks |
| `get_device_cert()` | Common | Device certificate (subject, issuer, validity) |
| `list_authorized_clients()` | Authorization | Best-effort cloud listing of paired keys; not authoritative for local key verification |
| `add_authorized_client()` | Authorization | Register a public key for local signed LAN control |
| `remove_authorized_client()` | Authorization | Remove a paired public key; Fleet API route is inferred and not hardware-verified |
| `get_signed_commands_public_key()` | Authorization | Gateway's public key for signed commands |
| `get_backup_events()` | TEG | Backup event history (may timeout on some firmware) |
| `schedule_backup_event()` | TEG | Schedule a manual backup event |
| `cancel_backup_event()` | TEG | Cancel a scheduled backup event |
| `dispatch_battery_power(power_watts, duration_seconds)` | TEG | Timed battery power setpoint: watts, positive discharges, negative charges; 1 to 86400 seconds |
| `resume_battery_operation()` | TEG | Release a `dispatch_battery_power` setpoint |
| `get_config_json()` | FileStore | The gateway's whole config.json, as `{"response": config}` |
| `set_config_json(min_site_meter_power_ac, max_site_meter_power_ac, on_grid_solar_curtailment_enabled)` | FileStore | Set any of the grid export limit, grid import limit and on-grid solar curtailment in config.json |
| `set_export_limit(kilowatts)`, `set_import_limit(kilowatts)`, `set_on_grid_solar_curtailment(enabled)` | FileStore | One `set_config_json` setting each, with `PowerwallClient`'s local names and units |

`dispatch_battery_power` holds the setpoint for `duration_seconds`, then the
gateway returns to its configured operating mode by itself. Keep durations
short and re-send to renew. The reply is an empty acknowledgement, not
readback: read `live_status()` to see what the battery does. A setpoint was
seen to discharge below the backup reserve and to export with export set to
`pv_only`/`never` (Powerwall 2, Backup Gateway 1, firmware 26.34.0). The
gateway refuses (it does not clamp) a request above its power limit, seen at
10,000 W, which can be below the combined battery rating. On the signed path
that refusal raises `DeviceUnexpectedResponse` with code 11 (OUT_OF_RANGE).
The method has the same name,
arguments, units, sign and limits as `PowerwallClient`'s local
`dispatch_battery_power`, so `EnergySiteRouter` can send it on either path.

`set_config_json` reads config.json, changes only the given `site_info` keys and writes it back with the hash from that read, so the gateway refuses the write if the file changed in between. `min_site_meter_power_ac` is the export limit in kW as negative site-meter power (-1000 to 0) and `max_site_meter_power_ac` is the import limit in kW (0 to 1000); other values raise `ValueError` before any request. The reply is `{"response": {<the three settings as stored>, "applied": bool}}`, read back from the gateway's answer to the write; when `applied` is false, read `get_config_json()` again before retrying. These are signed filestore commands only: the signed cloud path has not yet been tried on a live gateway.

### Wall Connector commands

These methods address a Gen 3 Wall Connector on the site by its DIN (`din` in `site_info()`'s `components.wall_connectors`). Each is an unsigned `grpc_command` with `identifier_type` 4 and the DIN as `target_id`, even when the site has a signing key, and returns the body of the connector's reply. `TeslemetryEnergySite` has no Wall Connector routes yet and raises `NotImplementedError` without sending anything.

| Method | Description |
|--------|-------------|
| `get_wall_connector_config(din)` | `GetConfigResponse`: settings, Wi-Fi, charge schedule, time source |
| `get_wall_connector_recent_vehicles(din)` | VINs of recently connected vehicles |
| `set_wall_connector_charge_schedule(din, enabled, start_seconds, end_seconds, time_zone_id, utc_offset_seconds, day_bitmask=127)` | Charge only inside the window (seconds since local midnight) on the given days (Sunday 1 ... Saturday 64). A window crossing midnight is sent as two periods, the one after midnight on the following days |
| `start_wall_connector_charging(din)`, `stop_wall_connector_charging(din)` | Start or stop the current session. Start overrides the schedule for that session |
| `set_wall_connector_third_party_vehicle_mode(din, mode)` | Which vehicles may charge (`WallConnectorThirdPartyVehicleMode`) |

The schedule applies to every vehicle and can stop an active charge. The connector stores one UTC offset, so send the schedule again after a daylight saving change. `set_wall_connector_charge_schedule` raises `DeviceUnexpectedResponse` with `{"code", "message"}` as `data` unless the connector answers `WC_CHARGE_SCHEDULE_ERROR_NONE`. A changed third-party vehicle mode may not stop a vehicle that is already charging.

### Example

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
            energy_site = api.energySites.create(12345)

            # Get gateway system information
            system_info = await energy_site.get_system_info()
            print(system_info)

            # Get networking status
            networking = await energy_site.get_networking_status()
            print(networking)

            # List authorized clients (paired keys)
            clients = await energy_site.list_authorized_clients()
            print(clients)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```
