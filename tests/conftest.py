"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Iterator
import json
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant

from custom_components.felicity_inverter.const import DEFAULT_PORT, DOMAIN

from .common import INVERTER_SERIAL, STICK_INFO_RAW, snapshot

STICK_HOST = "192.0.2.10"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def stick() -> Iterator[AsyncMock]:
    """Replace the TCP client with one that answers the recorded snapshot."""
    with patch(
        "custom_components.felicity_inverter.FelicityClient", autospec=True
    ) as client_class:
        client = client_class.return_value
        client.async_get_realtime.return_value = snapshot()
        client.async_get_info.return_value = json.loads(STICK_INFO_RAW)
        yield client


async def setup_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Add a config entry and set the integration up from it."""
    config_entry = MockConfigEntry(
        domain=DOMAIN, unique_id=INVERTER_SERIAL, data={CONF_HOST: STICK_HOST, CONF_PORT: DEFAULT_PORT}
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
async def entry(hass: HomeAssistant, stick: AsyncMock) -> MockConfigEntry:
    """Set the integration up against the recorded snapshot."""
    return await setup_entry(hass)
