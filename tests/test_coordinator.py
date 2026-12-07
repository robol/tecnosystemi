"""Test bounded stale data and recovery using Home Assistant's coordinator."""

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock

from aiohttp import (
    ClientConnectionError,
    ClientConnectorDNSError,
    ClientConnectorError,
    ClientPayloadError,
    ClientResponseError,
)
from aiohttp.client_reqrep import ConnectionKey
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import CoordinatorEntity, UpdateFailed
import pytest
import pytest_asyncio

from custom_components.tecnosystemi.api import Plant
from custom_components.tecnosystemi.const import MAX_STALE_AGE
from custom_components.tecnosystemi.coordinator import TecnosystemiCoordinator

CONNECTION_KEY = ConnectionKey(
    "proair.azurewebsites.net", 443, True, True, None, None, None
)
NETWORK_ERRORS = [
    ClientConnectorError(CONNECTION_KEY, ConnectionRefusedError(111, "Refused")),
    ClientConnectorDNSError(CONNECTION_KEY, OSError("DNS lookup timed out")),
    ClientConnectionError("Connection lost"),
    ClientPayloadError("Response interrupted"),
    TimeoutError("Request timed out"),
]


@pytest_asyncio.fixture
async def coordinator(tmp_path, monkeypatch):
    """Create a real coordinator with a mock API and monotonic clock."""
    hass = HomeAssistant(str(tmp_path))
    entry = MagicMock(spec=ConfigEntry)
    entry.data = {"device_pin": "1234"}
    entry.pref_disable_polling = False
    entry.state = ConfigEntryState.LOADED
    api = MagicMock()
    api.GetPlants = AsyncMock(
        return_value=[
            Plant(
                {
                    "LVPL_Id": 1,
                    "ListDevices": [
                        {"Serial": "device", "Name": "Polaris", "FWVer": "1"}
                    ],
                }
            )
        ]
    )
    api.getDeviceState = AsyncMock(return_value={"TempCan": 210})
    api.login = AsyncMock()
    clock = MagicMock(return_value=0.0)
    monkeypatch.setattr(
        "custom_components.tecnosystemi.coordinator.monotonic", clock
    )
    coordinator = TecnosystemiCoordinator(hass, entry, api)
    await coordinator._async_setup()
    yield coordinator, clock
    await hass.async_stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", NETWORK_ERRORS)
async def test_network_failure_keeps_recent_snapshot(coordinator, caplog, error):
    """Keep entities available without warning/error logs for a brief outage."""
    coordinator, clock = coordinator
    await coordinator.async_refresh()
    cached = coordinator.data
    coordinator.api.getDeviceState.reset_mock()
    coordinator.api.getDeviceState.side_effect = error
    clock.return_value = 60.0
    caplog.clear()

    await coordinator.async_refresh()

    assert coordinator.data is cached
    assert coordinator.device_state is cached
    assert CoordinatorEntity(coordinator).available
    assert coordinator._last_successful_update == 0.0
    assert coordinator.api.getDeviceState.await_count == (
        2 if isinstance(error, TimeoutError) else 1
    )
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.asyncio
async def test_grace_period_expires_and_recovers(coordinator, caplog):
    """Repeated failures cannot renew cached data; fresh data restores availability."""
    coordinator, clock = coordinator
    await coordinator.async_refresh()
    cached = coordinator.data
    entity = CoordinatorEntity(coordinator)
    coordinator.api.getDeviceState.side_effect = ClientConnectionError("Offline")
    max_age = MAX_STALE_AGE.total_seconds()

    for now in (60.0, max_age - 0.01):
        clock.return_value = now
        await coordinator.async_refresh()
        assert entity.available
        assert coordinator.data is cached

    clock.return_value = max_age
    await coordinator.async_refresh()
    assert not entity.available
    assert coordinator.data is cached
    assert isinstance(coordinator.last_exception, UpdateFailed)
    assert coordinator._last_successful_update == 0.0

    clock.return_value += 60.0
    await coordinator.async_refresh()
    failures = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(failures) == 1

    coordinator.api.getDeviceState.side_effect = None
    coordinator.api.getDeviceState.return_value = {"TempCan": 220}
    clock.return_value += 60.0
    await coordinator.async_refresh()
    assert entity.available
    assert coordinator.data["1_device"]["TempCan"] == 220
    assert coordinator.data is not cached
    assert coordinator.device_state is coordinator.data
    assert coordinator._last_successful_update == clock.return_value

    # A new outage gets a new grace period measured from that real success.
    coordinator.api.getDeviceState.side_effect = ClientConnectionError("Offline")
    clock.return_value += 60.0
    await coordinator.async_refresh()
    assert entity.available
    assert coordinator.data["1_device"]["TempCan"] == 220


@pytest.mark.asyncio
@pytest.mark.parametrize("error", NETWORK_ERRORS)
async def test_initial_failure_has_no_cache(coordinator, error):
    """A failed first refresh must allow Home Assistant to retry setup."""
    coordinator, _ = coordinator
    coordinator.config_entry.state = ConfigEntryState.SETUP_IN_PROGRESS
    coordinator.api.getDeviceState.side_effect = error

    with pytest.raises(ConfigEntryNotReady):
        await coordinator.async_config_entry_first_refresh()

    assert coordinator.data is None
    assert coordinator._last_successful_update is None
    assert not CoordinatorEntity(coordinator).available


@pytest.mark.asyncio
async def test_timeout_retry_can_refresh_data(coordinator, caplog):
    """A successful second attempt is a real success, including its timestamp."""
    coordinator, clock = coordinator
    await coordinator.async_refresh()
    coordinator.api.getDeviceState.reset_mock()
    coordinator.api.getDeviceState.side_effect = [
        TimeoutError("Request timed out"),
        {"TempCan": 220},
    ]
    clock.return_value = 60.0
    caplog.clear()

    await coordinator.async_refresh()

    assert coordinator.api.getDeviceState.await_count == 2
    assert coordinator.data["1_device"]["TempCan"] == 220
    assert coordinator._last_successful_update == 60.0
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.asyncio
async def test_partial_poll_does_not_replace_snapshot(coordinator):
    """A failure on the second device must not publish the first device's update."""
    coordinator, clock = coordinator
    second_device = Plant(
        {"ListDevices": [{"Serial": "second", "Name": "Second", "FWVer": "1"}]}
    ).getDevices()[0]
    coordinator._plants[0].ListDevices.append(second_device)
    coordinator.api.getDeviceState.side_effect = [{"TempCan": 210}, {"TempCan": 220}]
    await coordinator.async_refresh()
    cached = coordinator.data
    coordinator.api.getDeviceState.side_effect = [
        {"TempCan": 230},
        ClientConnectionError("Offline"),
    ]
    clock.return_value = 60.0

    await coordinator.async_refresh()

    assert coordinator.data is cached
    assert coordinator.device_state is cached
    assert coordinator.data["1_device"]["TempCan"] == 210
    assert coordinator.data["1_second"]["TempCan"] == 220
    assert coordinator._last_successful_update == 0.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Login rejected"),
        ClientResponseError(
            MagicMock(real_url="https://proair.azurewebsites.net"),
            (),
            status=401,
            message="Unauthorized",
        ),
        ValueError("Invalid response data"),
    ],
)
async def test_non_network_errors_are_not_hidden(coordinator, error):
    """The grace period must not hide API, authentication, or programming errors."""
    coordinator, clock = coordinator
    await coordinator.async_refresh()
    coordinator.api.getDeviceState.side_effect = error
    clock.return_value = 60.0

    await coordinator.async_refresh()

    assert not CoordinatorEntity(coordinator).available
    assert coordinator._last_successful_update == 0.0

    # A subsequent network failure must not resurrect entities before a success.
    coordinator.api.getDeviceState.side_effect = ClientConnectionError("Offline")
    await coordinator.async_refresh()
    assert not CoordinatorEntity(coordinator).available


@pytest.mark.asyncio
async def test_missing_state_after_login_is_not_hidden(coordinator):
    """Failure to retrieve state after reauthentication remains an update failure."""
    coordinator, clock = coordinator
    await coordinator.async_refresh()
    coordinator.api.getDeviceState.return_value = None
    clock.return_value = 60.0

    await coordinator.async_refresh()

    coordinator.api.login.assert_awaited_once()
    assert not CoordinatorEntity(coordinator).available
    assert isinstance(coordinator.last_exception, UpdateFailed)


@pytest.mark.asyncio
async def test_cancellation_is_not_hidden(coordinator):
    """Shutdown cancellation must propagate through the stale-data handler."""
    coordinator, _ = coordinator
    await coordinator.async_refresh()
    coordinator.api.getDeviceState.side_effect = asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await coordinator._async_update_data()
