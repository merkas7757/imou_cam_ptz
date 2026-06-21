"""Tests for imouapi.channel_entity (ImouSensor / ImouButton / ImouSelect).

The api_client is an AsyncMock, so no HTTP or HA is required.
"""
from unittest.mock import AsyncMock

import pytest

from imouapi.channel_entity import ImouButton, ImouSelect, ImouSensor
from imouapi.exceptions import InvalidResponse


# ---------------------------------------------------------------------------
# ImouEntity shared getters (exercised via ImouSensor)
# ---------------------------------------------------------------------------


def test_entity_getters_and_enabled_flag():
    """The common getters return what was passed in; enabled defaults to True."""
    sensor = ImouSensor(AsyncMock(), "D1", "0", "status", "")
    assert sensor.get_device_id() == "D1"
    assert sensor.get_channel_id() == "0"
    assert sensor.get_type() == "status"
    assert sensor.get_name() == "status "  # f"{sensor_type} {sensor_param}"
    assert sensor.get_description() == "Status "  # f"{SENSORS[status]} {sensor_param}"
    assert sensor.get_attributes() == {}
    assert sensor.is_enabled() is True
    assert sensor.is_updated() is False
    sensor.set_enabled(False)
    assert sensor.is_enabled() is False


# ---------------------------------------------------------------------------
# ImouSensor: status mapping
# ---------------------------------------------------------------------------


async def test_status_sensor_online_device_and_channel():
    """An online device with an online channel resolves to 'Online'."""
    api = AsyncMock()
    api.async_api_deviceOnline.return_value = {
        "onLine": "1",
        "channels": [{"channelId": "0", "onLine": "1"}],
    }
    sensor = ImouSensor(api, "D1", "0", "status", "")
    await sensor.async_update()
    assert sensor.get_state() == "Online"
    assert sensor.is_updated() is True


async def test_status_sensor_channel_offline():
    """An online device with an offline channel resolves to 'Offline'."""
    api = AsyncMock()
    api.async_api_deviceOnline.return_value = {
        "onLine": "1",
        "channels": [{"channelId": "0", "onLine": "0"}],
    }
    sensor = ImouSensor(api, "D1", "0", "status", "")
    await sensor.async_update()
    assert sensor.get_state() == "Offline"


async def test_status_sensor_channel_not_found_is_unknown():
    """When the channel isn't in the list, the state is 'Unknown'."""
    api = AsyncMock()
    api.async_api_deviceOnline.return_value = {
        "onLine": "1",
        "channels": [{"channelId": "1", "onLine": "1"}],  # no channel "0"
    }
    sensor = ImouSensor(api, "D1", "0", "status", "")
    await sensor.async_update()
    assert sensor.get_state() == "Unknown"


async def test_status_sensor_unknown_device_online_value_is_unknown():
    """An unrecognized device onLine value resolves to 'Unknown'."""
    api = AsyncMock()
    api.async_api_deviceOnline.return_value = {
        "onLine": "99",  # not in ONLINE_STATUS
        "channels": [{"channelId": "0", "onLine": "1"}],
    }
    sensor = ImouSensor(api, "D1", "0", "status", "")
    await sensor.async_update()
    assert sensor.get_state() == "Unknown"


async def test_status_sensor_missing_online_raises_invalid_response():
    """A response without 'onLine' raises InvalidResponse."""
    api = AsyncMock()
    api.async_api_deviceOnline.return_value = {"channels": [{"channelId": "0", "onLine": "1"}]}
    sensor = ImouSensor(api, "D1", "0", "status", "")
    with pytest.raises(InvalidResponse):
        await sensor.async_update()


async def test_disabled_sensor_is_not_updated():
    """A disabled sensor skips the API call and stays uninitialized."""
    api = AsyncMock()
    sensor = ImouSensor(api, "D1", "0", "status", "")
    sensor.set_enabled(False)
    await sensor.async_update()
    assert sensor.get_state() is None
    assert sensor.is_updated() is False
    api.async_api_deviceOnline.assert_not_awaited()


# ---------------------------------------------------------------------------
# ImouButton: press actions
# ---------------------------------------------------------------------------


async def test_restart_button_presses_restart_device():
    """Pressing the restartDevice button calls async_api_restartDevice."""
    api = AsyncMock()
    button = ImouButton(api, "D1", "0", "restartDevice", "")
    await button.async_press()
    api.async_api_restartDevice.assert_awaited_once_with("D1")
    assert button.is_updated() is True


async def test_turn_collection_button_presses_turn_collection():
    """Pressing the turnCollection button calls async_api_turnCollection with the param."""
    api = AsyncMock()
    button = ImouButton(api, "D1", "0", "turnCollection", "parking")
    await button.async_press()
    api.async_api_turnCollection.assert_awaited_once_with("D1", "0", "parking")


async def test_disabled_button_does_nothing():
    """A disabled button makes no API call."""
    api = AsyncMock()
    button = ImouButton(api, "D1", "0", "restartDevice", "")
    button.set_enabled(False)
    await button.async_press()
    api.async_api_restartDevice.assert_not_awaited()
    assert button.is_updated() is False


# ---------------------------------------------------------------------------
# ImouSelect: options + select_option
# ---------------------------------------------------------------------------


async def test_select_update_builds_options_from_collections():
    """async_update populates available options prefixed with a placeholder."""
    api = AsyncMock()
    api.async_api_getCollection.return_value = {
        "collections": [{"name": "parking"}, {"name": "street"}]
    }
    select = ImouSelect(api, "D1", "0", "turnCollection", "")
    await select.async_update()
    assert select.get_available_options() == ["⬇ Select a point ⬇", "parking", "street"]
    assert select.get_current_option() == "⬇ Select a point ⬇"
    assert select.is_updated() is True


async def test_select_option_placeholder_is_a_noop():
    """Selecting the placeholder (first) option does not call the API."""
    api = AsyncMock()
    api.async_api_getCollection.return_value = {"collections": [{"name": "parking"}]}
    select = ImouSelect(api, "D1", "0", "turnCollection", "")
    await select.async_update()
    await select.async_select_option("⬇ Select a point ⬇")
    api.async_api_turnCollection.assert_not_awaited()


async def test_select_option_calls_turn_collection_and_resets():
    """Selecting a real option calls the API and resets to the placeholder."""
    api = AsyncMock()
    api.async_api_getCollection.return_value = {"collections": [{"name": "parking"}]}
    select = ImouSelect(api, "D1", "0", "turnCollection", "")
    await select.async_update()
    await select.async_select_option("parking")
    api.async_api_turnCollection.assert_awaited_once_with("D1", "0", "parking")
    assert select.get_current_option() == "⬇ Select a point ⬇"