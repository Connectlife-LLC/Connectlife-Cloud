"""Tests for DeviceInfo online mapping and WebSocket cache updates."""

from __future__ import annotations

import base64
import json
from unittest.mock import AsyncMock, Mock

import pytest

from connectlife_cloud.api import HisenseApiClient
from connectlife_cloud.models import DeviceInfo
from connectlife_cloud.websocket import parse_websocket_content


def test_is_online_when_offline_state_is_zero() -> None:
    device = DeviceInfo({"deviceId": "1", "puid": "p1", "offlineState": 0})
    assert device.is_online is True


def test_is_offline_when_offline_state_is_one() -> None:
    device = DeviceInfo({"deviceId": "1", "puid": "p1", "offlineState": 1})
    assert device.is_online is False


def test_parse_websocket_content_from_json_string() -> None:
    content = parse_websocket_content('{"puid": "abc", "onlinestats": "1"}')
    assert content == {"puid": "abc", "onlinestats": "1"}


def test_apply_websocket_wifi_status_sets_online() -> None:
    client = HisenseApiClient(token="static", session=Mock())
    client._devices["dev"] = DeviceInfo(
        {"deviceId": "dev", "puid": "p1", "offlineState": 1}
    )

    updated = client.apply_websocket_message(
        {
            "msgTypeCode": "status_wifistatus",
            "content": {"puid": "p1", "onlinestats": "1"},
        }
    )

    assert updated is not None
    assert updated.is_online is True
    assert updated.offline_state == 0


def test_apply_websocket_device_status_merges_properties() -> None:
    client = HisenseApiClient(token="static", session=Mock())
    client._devices["dev"] = DeviceInfo(
        {
            "deviceId": "dev",
            "puid": "p1",
            "offlineState": 0,
            "statusList": {"t_power": "1"},
        }
    )
    nested = base64.b64encode(json.dumps({"t_work_mode": "1"}).encode()).decode()

    updated = client.apply_websocket_message(
        {
            "msgTypeCode": "status_devicestatus",
            "content": json.dumps(
                {
                    "puid": "p1",
                    "status": nested,
                    "properties": {"t_temp": "24"},
                }
            ),
        }
    )

    assert updated is not None
    assert updated.status["t_power"] == "1"
    assert updated.status["t_work_mode"] == "1"
    assert updated.status["t_temp"] == "24"


@pytest.mark.asyncio
async def test_static_token_is_wrapped_as_getter() -> None:
    client = HisenseApiClient(token="abc", session=Mock())
    assert await client._access_token() == "abc"


@pytest.mark.asyncio
async def test_callable_token_getter_is_used() -> None:
    getter = AsyncMock(return_value="fresh-token")
    client = HisenseApiClient(token=getter, session=Mock())
    assert await client._access_token() == "fresh-token"
    getter.assert_awaited_once()


@pytest.mark.asyncio
async def test_injected_session_is_not_closed() -> None:
    session = Mock()
    session.closed = False
    session.close = AsyncMock()
    client = HisenseApiClient(token="abc", session=session)
    await client.async_cleanup()
    session.close.assert_not_called()
