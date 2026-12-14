"""Tests for the integration setup module."""

from __future__ import annotations

from unittest.mock import AsyncMock

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.felicity_inverter import async_remove_config_entry_device

from .common import INVERTER_SERIAL, PACK_SERIAL, snapshot


def device_of(hass: HomeAssistant, entry: MockConfigEntry, serial: str) -> dr.DeviceEntry:
    """Return the device of this config entry with the given serial."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return next(device for device in devices if device.serial_number == serial)


class TestAsyncRemoveConfigEntryDevice:
    async def test_refuses_to_remove_the_inverter(
        self, hass: HomeAssistant, entry: MockConfigEntry
    ) -> None:
        inverter_device = device_of(hass, entry, INVERTER_SERIAL)

        assert await async_remove_config_entry_device(hass, entry, inverter_device) is False

    async def test_refuses_to_remove_a_pack_that_still_answers(
        self, hass: HomeAssistant, entry: MockConfigEntry
    ) -> None:
        pack_device = device_of(hass, entry, PACK_SERIAL)

        assert await async_remove_config_entry_device(hass, entry, pack_device) is False

    async def test_allows_removing_a_pack_that_stopped_answering(
        self, hass: HomeAssistant, entry: MockConfigEntry, stick: AsyncMock
    ) -> None:
        pack_device = device_of(hass, entry, PACK_SERIAL)
        stick.async_get_realtime.return_value = snapshot(with_pack=False)
        await entry.runtime_data.async_refresh()

        assert await async_remove_config_entry_device(hass, entry, pack_device) is True
        assert (
            await async_remove_config_entry_device(
                hass, entry, device_of(hass, entry, INVERTER_SERIAL)
            )
            is False
        )
