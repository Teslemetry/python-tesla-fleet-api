# Fleet API for Vehicles

This document provides detailed examples for using the Fleet API for vehicles.

## List Products

The `TeslaFleetApi` class provides methods to interact with the Fleet API for vehicles. Here's a basic example to list all products (vehicles and energy sites):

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
            data = await api.products()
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

Example command lines:

```
command=vehicle_data transport=fleet result=success
command=set_charge_limit transport=fleet result=True reason=
```

Responses that are valid JSON but not objects, such as `null`, lists, or
scalars, are returned unchanged and log as `result=success`.

PINs, passwords and tokens are logged as `[redacted]`. Everything else in a
request and its response, including VINs and locations, is logged as sent.

## Create a Vehicle

You can create a `VehicleFleet` instance for a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
            data = await vehicle.vehicle_data()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Read Cached Vehicle Data

`vehicle_data_cached()` returns the last data the vehicle reported to Tesla. It
works while the vehicle is asleep or offline, and never wakes it:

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
            vehicle = api.vehicles.createFleet("<vin>")
            data = await vehicle.vehicle_data_cached()
            print(data)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

It has fewer fields than `vehicle_data()` and never includes location or media.
It can be hours old, so check the `timestamp` of each block. It raises `NotFound`
when Tesla has no cached data for the vehicle, and `PreconditionFailed` when the
vehicle does not support cached data.

## Read Service History

`service_history(page, per_page)` returns finished service visits, newest first.
Read pages until `pagination.next` is null, and de-duplicate by
`service_visit_id`, because a visit that completes during a read can show on two
pages. `service_visit(service_visit_id)` adds the work performed and its cost:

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
            vehicle = api.vehicles.createFleet("<vin>")
            visits = {}
            page = 1
            while page is not None:
                history = await vehicle.service_history(page=page, per_page=50)
                for visit in history["response"]:
                    visits[visit["service_visit_id"]] = visit
                page = history["pagination"]["next"]

            for service_visit_id in visits:
                visit = await vehicle.service_visit(service_visit_id)
                print(visit["response"]["work_items"], visit["response"]["cost"])
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

`cost` can be null and `work_items` empty, such as when a visit has no final
invoice.

Teslemetry serves service history only on teslemetry.com's API, not on the
teslemetry.pro business API; cached vehicle data is on both. Tessie does not list
any of these endpoints.

## Wake Up Vehicle

You can wake up a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
            wake_up_response = await vehicle.wake_up(wait=True)
            print(wake_up_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

The wake request returns before the vehicle is awake. `wake_up(wait=True,
timeout=60)` polls `vehicle()` every few seconds until its state is `"online"`
and returns that response, raising `VehicleOffline` if it is not within
`timeout` seconds. It polls the vehicle endpoint rather than repeating the
rate-limited wake request. Plain `wake_up()` returns the wake response
immediately.

## Lock/Unlock Vehicle

You can lock or unlock a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
            lock_response = await vehicle.door_lock()
            print(lock_response)
            unlock_response = await vehicle.door_unlock()
            print(unlock_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Seat climate

Use the position enum for each command. For example, the front left seat is
`HeatSeat.FRONT_LEFT` (0) for heating and `CoolSeat.FRONT_LEFT` (1) for cooling.

```python
from tesla_fleet_api.const import AutoSeat, CoolSeat, HeatSeat, Level

await vehicle.remote_seat_heater_request(HeatSeat.FRONT_LEFT, Level.LOW)
await vehicle.remote_seat_cooler_request(CoolSeat.FRONT_RIGHT, Level.MEDIUM)
await vehicle.remote_auto_seat_climate_request(AutoSeat.FRONT_LEFT, True)
```

`Seat` is an alias for `HeatSeat`. Integer positions follow the Fleet API
numbering for each command. For example, `2` selects the rear left heater,
the front right cooler, or the front right automatic climate control.
Cooling rejects `Seat` and `HeatSeat` members to avoid selecting a different
seat with the same number.

Fleet REST documents cooling for the two front seats. Signed and Bluetooth
commands can also encode `CoolSeat.REAR_LEFT` (3) and `CoolSeat.REAR_RIGHT` (4)
for vehicles with second-row cooling.

## Start/Stop Charging

You can start or stop charging a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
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
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )

        try:
            vehicle = api.vehicles.createFleet("<vin>")
            set_charge_limit_response = await vehicle.set_charge_limit(80)
            print(set_charge_limit_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Flash Lights

You can flash the lights of a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
            flash_lights_response = await vehicle.flash_lights()
            print(flash_lights_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```

## Honk Horn

You can honk the horn of a specific vehicle using its VIN:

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
            vehicle = api.vehicles.createFleet("<vin>")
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
from tesla_fleet_api.exceptions import TeslaFleetError

async def main():
    async with aiohttp.ClientSession() as session:
        api = TeslaFleetApi(
            access_token="<access_token>",
            session=session,
            region="na",
        )

        try:
            vehicle = api.vehicles.createFleet("<vin>")
            remote_start_response = await vehicle.remote_start_drive()
            print(remote_start_response)
        except TeslaFleetError as e:
            print(e)

asyncio.run(main())
```
