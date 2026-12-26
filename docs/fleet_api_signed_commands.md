# Fleet API with Signed Vehicle Commands

This document provides detailed examples for using the Fleet API with signed vehicle commands.

## Handshake

The `VehicleSigned` class provides methods to interact with the Fleet API using signed vehicle commands. Here's a basic example to perform a handshake:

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
            await vehicle.handshake()
            print("Handshake successful")
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Wake Up Vehicle

You can wake up a specific vehicle using its VIN:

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
            await vehicle.handshake()
            wake_up_response = await vehicle.wake_up()
            print(wake_up_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Lock/Unlock Vehicle

You can lock or unlock a specific vehicle using its VIN:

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
            await vehicle.handshake()
            lock_response = await vehicle.door_lock()
            print(lock_response)
            unlock_response = await vehicle.door_unlock()
            print(unlock_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Start/Stop Charging

You can start or stop charging a specific vehicle using its VIN:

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
            await vehicle.handshake()
            start_charging_response = await vehicle.charge_start()
            print(start_charging_response)
            stop_charging_response = await vehicle.charge_stop()
            print(stop_charging_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Set Charge Limit

You can set the charge limit for a specific vehicle using its VIN:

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
            await vehicle.handshake()
            set_charge_limit_response = await vehicle.set_charge_limit(80)
            print(set_charge_limit_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Other Charging Commands

Signed commands also include `charge_standard()`, `charge_max_range()`,
`set_charging_amps(charging_amps)`, schedule configuration, and charge-port
door commands. These methods share the same signatures as the Fleet API vehicle
commands, but are sent through the signed-command protocol.

`manual_preconditioning_start()` and `manual_preconditioning_stop()` start and
stop battery preconditioning for fast charging. They are signed-only: the
Fleet API has no REST endpoint for them. Over Bluetooth, `charge_state()`
carries `manual_precon_supported`, `manual_precon_allowed` and
`manual_precon_status`. The command is not yet confirmed on a live vehicle.

`set_scheduled_charging()` and `set_scheduled_departure()` both update the
vehicle's shared `scheduled_charging_mode`. Disabling one mode while the other
is active can turn scheduled charging/departure off entirely, so callers that
toggle either setting should read the current `charge_state()` first and
restore the prior mode and fields when preserving the other schedule matters.

For signed commands, `set_scheduled_departure()` sends `enable`,
`departure_time`, weekday/all-week recurrence choices, and
`end_off_peak_time`. The signed-command protobuf has no on/off fields for
preconditioning or off-peak charging, so each recurrence is sent only when its
`*_enabled` or `*_weekdays_only` argument is true and left unset (off)
otherwise.

`add_charge_schedule()` and `add_precondition_schedule()` take `days_of_week`
as a bitmask (Sunday 1 to Saturday 64) or comma-joined day names such as
`"monday,tuesday"`. Without an `id`, a signed command gives the new schedule its
own `id`, based on the current time in milliseconds; pass an existing `id` to
modify that schedule.

`charge_standard()` is not treated as a no-op by all vehicles: if the current
charge limit already equals `charge_limit_soc_std`, the vehicle may reject the
command with `already_standard`.

## Signed Command Retries

Signed commands can be re-signed and re-sent by the library after a WAIT status
or an epoch/token fault, up to 3 times (4 sends in total). An invalid signature
fault is retried only once, using any session info the vehicle included in its
reply; if the fault repeats, `TeslaFleetMessageFaultInvalidSignature` is raised.
This applies only to commands the library signs itself, through the Fleet API or
over Bluetooth, not to Teslemetry or Tessie vehicles. For non-idempotent commands,
that retry window can apply the same command more than once if the first attempt
actually executed despite the WAIT/fault reply. Verify commands such as media
toggles, volume steps, and schedule add/remove operations by reading absolute
state after the call instead of relying on the number of send attempts.

`adjust_volume(volume)` accepts absolute volume values from `0.0` through
`11.0`, matching the Fleet API command validation.

## Vehicle Image State

`vehicle_image_state(image_type, *, chunk_size=16384)` retrieves a rendered
vehicle image over the signed-command channel and returns its assembled
`bytes`. It is available on both `VehicleSigned` and `VehicleBluetooth`.

```python
from tesla_fleet_api.const import VehicleImageType

image = await vehicle.vehicle_image_state(
    VehicleImageType.AUTOPILOT_VISUALIZATION_WRAP
)
```

Use `VehicleImageType.LICENSE_PLATE` for the license-plate placement image.
The method first reads the image's declared size, then requests and reassembles
the data in `chunk_size` pages. `chunk_size` must be a positive integer.

## Troubleshooting: Debug Logging

Enable the `tesla_fleet_api` logger at `DEBUG` to log each signed command's
protobuf command name, `transport=fleet`, and result:

```python
import logging

logging.basicConfig(level=logging.DEBUG)
logging.getLogger("tesla_fleet_api").setLevel(logging.DEBUG)
```

For signed commands, `command` is the underlying VCSEC or infotainment field
name (for example `RKE_ACTION_LOCK` or `chargingSetLimitAction`), not the Python
method name.

PINs, passwords and tokens are logged as `[redacted]`. Everything else in a
request and its response, including VINs and locations, is logged as sent.

## Flash Lights

You can flash the lights of a specific vehicle using its VIN:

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
            await vehicle.handshake()
            flash_lights_response = await vehicle.flash_lights()
            print(flash_lights_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Navigation and Dashcam Commands

Signed commands include the navigation and dashcam command methods:

- `navigation_request(value)`
- `navigation_gps_request(lat, lon, order=NavigationOrder.REPLACE)`
- `navigation_sc_request(id, order=NavigationOrder.REPLACE)`
- `navigation_waypoints_request(waypoints)`
- `navigation_gps_destination_request(lat, lon, destination, order)`
- `dashcam_save_clip()`

`order` is a `NavigationOrder` from `tesla_fleet_api.const`, on every connection:
`REPLACE` replaces the trip, `PREPEND` adds the next stop, and `APPEND` adds the
last stop. Numbers raise `ValueError`. `id` is the Supercharger's location id.

## Honk Horn

You can honk the horn of a specific vehicle using its VIN:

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
            await vehicle.handshake()
            honk_horn_response = await vehicle.honk_horn()
            print(honk_horn_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Remote Start

You can remotely start a specific vehicle using its VIN:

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
            await vehicle.handshake()
            remote_start_response = await vehicle.remote_start_drive()
            print(remote_start_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Climate Commands

`VehicleSigned` supports signed climate command methods including
`auto_conditioning_start()`, `auto_conditioning_stop()`, `set_temps()`,
`set_climate_keeper_mode()`, `set_cabin_overheat_protection()`,
`set_cop_temp()`, `set_bioweapon_mode()`, `set_preconditioning_max()`,
`set_recirculation()`, the remote seat heater/cooler methods, and the
remote steering-wheel heat methods.

Remote seat and steering-wheel comfort commands can be rejected by the vehicle
with `cabin comfort remote settings not enabled` when
`climate_state().remote_heater_control_enabled` is false. That field is a
read-only vehicle setting; the library has no command to enable it.

## Low Power / Keep Accessory Power Modes

These are signed-only commands with no Fleet API REST equivalent. `set_low_power_mode` reduces standby power consumption while the vehicle is parked, and `set_keep_accessory_power_mode` keeps 12V accessory power available while parked. Both take a single `bool` to turn the mode on or off:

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
            await vehicle.handshake()
            low_power_response = await vehicle.set_low_power_mode(True)
            print(low_power_response)
            accessory_power_response = await vehicle.set_keep_accessory_power_mode(True)
            print(accessory_power_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Fleet Telemetry Configuration (signed JWS)

Vehicles on the vehicle command protocol take their telemetry configuration as a
signed JWS (the `fleet_telemetry_config_jws` endpoint Tesla's `vehicle-command`
proxy uses). `VehicleSigned.fleet_telemetry_config_create` takes the same `{"vins": [...], "config": {...}}` body, signs `config` as a
`Tesla.SS256` JWS with the command key (the one registered as your application's
public key), and posts it to `fleet_telemetry_config_jws`. Any `iss`/`aud` in
`config` are overwritten, matching Tesla's `vehicle-command` proxy.

```python
import asyncio
import time
import aiohttp
from tesla_fleet_api import TeslaFleetApi
from tesla_fleet_api.tesla.vehicle.signed import VehicleSigned

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )
        await api.get_private_key("private_key.pem")
        vehicle = VehicleSigned(api, "<vin>")
        response = await vehicle.fleet_telemetry_config_create(
            {
                "vins": ["<vin>"],
                "config": {
                    "hostname": "telemetry.example.com",
                    "port": 443,
                    "ca": "<PEM CA chain>",
                    "exp": int(time.time()) + 30 * 24 * 3600,
                    "fields": {"BatteryLevel": {"interval_seconds": 300}},
                },
            }
        )
        print(response)

asyncio.run(main())
```

To sign without sending, `tesla_fleet_api.tesla.jws.sign_fleet_telemetry_config(private_key, config)`
returns the token for `VehicleFleet.fleet_telemetry_config_jws(vins, token)`.
