"""API client for Hisense ConnectLife."""

from __future__ import annotations

import base64
import binascii
import json
import logging
from collections.abc import Callable
from typing import Any

import aiohttp

from .client import ConnectLifeCloudClient
from .devices import BaseDeviceParser
from .exceptions import (
    ConnectLifeCloudAPIError,
    ConnectLifeCloudConnectionError,
    ConnectLifeCloudError,
)
from .models import DeviceInfo as HisenseDeviceInfo
from .websocket import (
    ConnectLifeWebSocket,
    TokenGetter,
    parse_websocket_content,
)

_LOGGER = logging.getLogger(__name__)

# Deprecated alias kept for integrations that import HisenseApiError from this module.
HisenseApiError = ConnectLifeCloudAPIError

WIFI_STATUS_MSG = "status_wifistatus"
DEVICE_STATUS_MSG = "status_devicestatus"


def _ensure_token_getter(token: str | TokenGetter) -> TokenGetter:
    """Normalize a static token or async getter into a TokenGetter."""
    if callable(token):
        return token

    static_token = token

    async def _token_getter() -> str:
        return static_token

    return _token_getter


class HisenseApiClient:
    """ConnectLife Cloud API client used by Home Assistant.

    Pass an async ``token_getter`` so each request and WebSocket reconnect
    uses a current access token. Optionally inject an ``aiohttp.ClientSession``
    (Home Assistant should pass ``async_get_clientsession(hass)``).
    """

    def __init__(
        self,
        token: str | TokenGetter,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        """Initialize API client."""
        self._token_getter = _ensure_token_getter(token)
        self._static_token = token if isinstance(token, str) else None
        self.client = ConnectLifeCloudClient(session=session)
        self._devices: dict[str, HisenseDeviceInfo] = {}
        self._websocket: ConnectLifeWebSocket | None = None

    @property
    def token(self) -> str | None:
        """Return the last static token, if one was provided."""
        return self._static_token

    @token.setter
    def token(self, value: str) -> None:
        """Replace a static access token (does not wrap a token getter)."""
        self._static_token = value
        self._token_getter = _ensure_token_getter(value)

    @property
    def devices(self) -> dict[str, HisenseDeviceInfo]:
        """Return the cached device map."""
        return self._devices

    async def _access_token(self) -> str:
        """Return a current access token."""
        return await self._token_getter()

    async def async_get_devices(self) -> dict[str, HisenseDeviceInfo]:
        """Get list of devices with their current status.

        Returns:
            Dictionary mapping device_id to DeviceInfo
        """
        _LOGGER.debug("Fetching device list with status")
        access_token = await self._access_token()

        try:
            devices_with_parsers = await self.client.get_devices_with_parsers(
                access_token,
            )

            for device_id, (device, parser) in devices_with_parsers.items():
                if "f_power_consumption" in parser.attributes:
                    try:
                        await self.client.update_power_consumption(
                            device, access_token
                        )
                    except ConnectLifeCloudConnectionError as power_err:
                        _LOGGER.debug(
                            "Network error updating power consumption for %s: %s",
                            device_id,
                            power_err,
                        )

                try:
                    await self.client.update_self_check_data(device, access_token)
                except ConnectLifeCloudConnectionError as self_check_err:
                    _LOGGER.debug(
                        "Network error updating self-check data for %s: %s",
                        device_id,
                        self_check_err,
                    )

                hisense_device = HisenseDeviceInfo(device.to_dict())
                self._devices[device_id] = hisense_device

        except ConnectLifeCloudError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise ConnectLifeCloudConnectionError(
                f"Error communicating with API: {err}"
            ) from err
        else:
            return self._devices

    async def async_setup_websocket(
        self, message_callback: Callable[[dict[str, Any]], None]
    ) -> None:
        """Ensure the WebSocket is connected and streaming updates.

        The callback still receives the decoded message dict. Device cache is
        updated first via :meth:`apply_websocket_message`.
        """
        if self._websocket is not None:
            return

        def _on_message(message: dict[str, Any]) -> None:
            self.apply_websocket_message(message)
            message_callback(message)

        self._websocket = ConnectLifeWebSocket(
            client=self.client,
            session=self.client.session,
            token_getter=self._token_getter,
            message_callback=_on_message,
        )
        await self._websocket.async_connect()

    async def async_cleanup(self) -> None:
        """Clean up WebSocket and owned HTTP resources."""
        if self._websocket is not None:
            await self._websocket.async_disconnect()
            self._websocket = None

        await self.client.close()

    async def get_device_status(self, device_id: str) -> dict[str, Any]:
        """Get device status from cached device list."""
        device = self._devices.get(device_id)
        if not device:
            devices = await self.async_get_devices()
            device = devices.get(device_id)
            if not device:
                raise ConnectLifeCloudAPIError(f"Device not found: {device_id}")

        return self.client.parse_device_status(device_id, device.status)

    async def async_control_device(
        self,
        puid: str,
        properties: dict[str, Any],
    ) -> dict[str, Any]:
        """Control device by setting properties."""
        _LOGGER.debug("Controlling device %s with properties: %s", puid, properties)
        access_token = await self._access_token()

        try:
            response = await self.client.control_device(
                puid, properties, access_token
            )
        except ConnectLifeCloudError:
            raise
        except (TimeoutError, aiohttp.ClientError) as err:
            raise ConnectLifeCloudConnectionError(
                f"Failed to control device: {err}"
            ) from err

        if response.get("success"):
            return {
                "success": True,
                "status": response.get("status", {}),
            }
        raise ConnectLifeCloudAPIError("Control failed")

    def get_parser(self, device_id: str) -> BaseDeviceParser | None:
        """Get parser for a device."""
        return self.client.get_parser(device_id)

    @property
    def parsers(self) -> dict[str, BaseDeviceParser]:
        """Get device parsers dictionary."""
        return self.client._parsers  # noqa: SLF001

    @property
    def static_data(self) -> dict[str, Any]:
        """Get static data dictionary."""
        return self.client._static_data  # noqa: SLF001

    def get_device_by_puid(self, puid: str | None) -> HisenseDeviceInfo | None:
        """Return a cached device matching ``puid``."""
        if not puid:
            return None
        for device in self._devices.values():
            if device.puid == puid:
                return device
        return None

    def apply_websocket_message(
        self, message: dict[str, Any]
    ) -> HisenseDeviceInfo | None:
        """Apply a decoded WebSocket payload to the device cache.

        Returns the updated device, or ``None`` when the message is ignored.
        """
        msg_type = message.get("msgTypeCode")
        if msg_type not in {WIFI_STATUS_MSG, DEVICE_STATUS_MSG}:
            return None

        content_data = parse_websocket_content(message.get("content"))
        if not content_data:
            return None

        device = self.get_device_by_puid(content_data.get("puid"))
        if not device:
            _LOGGER.debug(
                "Device with puid %s not found", content_data.get("puid")
            )
            return None

        device_data = device.to_dict()
        if msg_type == WIFI_STATUS_MSG:
            self._update_wifi_status(device_data, content_data)
        else:
            self._update_device_status(device_data, content_data)

        updated_device = HisenseDeviceInfo(device_data)
        device_key = next(
            (key for key, value in self._devices.items() if value.puid == device.puid),
            None,
        )
        if device_key:
            self._devices[device_key] = updated_device
        return updated_device

    @staticmethod
    def _update_wifi_status(
        device_data: dict[str, Any], content_data: dict[str, Any]
    ) -> None:
        """Map ``onlinestats`` onto ``offlineState`` (0 = online, 1 = offline)."""
        online_status = content_data.get("onlinestats")
        if online_status is None:
            return
        try:
            online = int(online_status) == 1
        except (TypeError, ValueError):
            _LOGGER.warning("Invalid onlinestats value: %s", online_status)
            return
        device_data["offlineState"] = 0 if online else 1

    @staticmethod
    def _update_device_status(
        device_data: dict[str, Any], content_data: dict[str, Any]
    ) -> None:
        """Merge properties and optional nested base64 status into statusList."""
        status_list = device_data.setdefault("statusList", {})
        if not isinstance(status_list, dict):
            status_list = {}
            device_data["statusList"] = status_list

        status = content_data.get("status")
        if status and isinstance(status, str):
            try:
                decoded = base64.b64decode(status).decode("utf-8")
                status_json = json.loads(decoded)
            except (
                json.JSONDecodeError,
                TypeError,
                UnicodeDecodeError,
                binascii.Error,
            ) as err:
                _LOGGER.warning("Failed to decode base64 status: %s", err)
            else:
                if isinstance(status_json, dict):
                    status_list.update(status_json)

        properties = content_data.get("properties", {})
        if isinstance(properties, dict):
            status_list.update(properties)
