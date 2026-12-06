# ConnectLife Cloud API Client

A Python client library for the ConnectLife Cloud API, designed for Home Assistant integrations.

## Features

- Async/await support
- Full type hints
- Comprehensive error handling
- Device management
- Real-time status updates
- Power consumption tracking
- Self-check diagnostics

## Installation

```bash
pip install connectlife-cloud
```

## Usage

```python
import asyncio
from connectlife_cloud import HisenseApiClient

async def token_getter() -> str:
    return "your_access_token"

async def main():
    client = HisenseApiClient(token=token_getter)

    try:
        devices = await client.async_get_devices()
        print(f"Found {len(devices)} devices")

        result = await client.async_control_device(
            puid="device_puid",
            properties={"t_power": "1"},
        )
        print(f"Control result: {result}")
    finally:
        await client.async_cleanup()

asyncio.run(main())
```

Pass an injected `aiohttp.ClientSession` as `session=` when embedding in Home Assistant (`async_get_clientsession(hass)`). A static `token="..."` string still works, but it will not refresh.

## API Reference

### ConnectLifeCloudClient

The main client class for interacting with the ConnectLife Cloud API.

#### Methods

- `get_devices(access_token)`: Get list of devices
- `control_device(puid, properties, access_token)`: Control a device
- `get_property_list(device_type_code, device_feature_code, access_token)`: Get device properties
- `query_static_data(puid, access_token)`: Query static device data
- `get_hour_power(date, puid, access_token)`: Get hourly power consumption
- `get_self_check(no_record, puid, access_token)`: Get device self-check info
- `get_devices_with_parsers(access_token)`: Get devices with their parsers
- `parse_device_status(device_id, status)`: Parse device status using appropriate parser

### Mode Converter

Utilities for converting device mode descriptions (Chinese or English) to standard Home Assistant strings.

**HVAC Mode Functions:**
- `convert_mode_to_ha_string(mode_description)`: Convert HVAC mode description to HA standard string
- `get_ha_mode_string(value_map, device_value)`: Get HA HVAC mode string from device value map
- `find_device_value_for_ha_mode(value_map, ha_mode_string)`: Find device value for given HA mode (reverse lookup)

**Fan Mode Functions:**
- `convert_fan_mode_to_ha_string(fan_description)`: Convert fan mode description to HA standard string
- `get_ha_fan_mode_string(value_map, device_value)`: Get HA fan mode string from device value map
- `find_device_value_for_ha_fan_mode(value_map, ha_fan_mode_string)`: Find device value for given HA fan mode (reverse lookup)

The library handles bilingual support internally, converting Chinese descriptions (自动, 制冷, 制热, etc.) to standard English strings that can be directly used with Home Assistant enums like `HVACMode("auto")`.

## License

MIT License
