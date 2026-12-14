"""Tests for the battery sensors."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.felicity_inverter.const import DEFAULT_SCAN_INTERVAL, DOMAIN
from custom_components.felicity_inverter.sensor import BATTERY_SENSORS, PACK_SENSORS

from .common import INVERTER_SERIAL, PACK_SERIAL, snapshot
from .conftest import setup_entry

INVERTER_BATTERY_STATES = {
    "battery_voltage": "51.89",
    "battery_current": "-2.0",
    "battery_power": "-108",
    "battery_soc": "24.0",
    "battery_temperature": "28",
}
PACK_STATES = {
    "voltage": "51.84",
    "current": "-1.3",
    "soc": "24.0",
    "soh": "100.0",
    "capacity": "100.0",
    "max_cell_voltage": "3.244",
    "min_cell_voltage": "3.241",
    "temperature": "29.0",
    "temperature_2": "28.5",
    "charge_voltage_limit": "57.6",
    "discharge_voltage_limit": "48.0",
    "charge_current_limit": "100.0",
    "discharge_current_limit": "100.0",
    "state_code": "960",
    "fault_code": "0",
    "warning_code": "0",
}


def state_of(hass: HomeAssistant, serial: str, key: str) -> str | None:
    """Return the state of the sensor with this unique id, None when not created."""
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{serial}_{key}")
    if entity_id is None:
        return None

    return hass.states.get(entity_id).state


async def poll(hass: HomeAssistant) -> None:
    """Advance the clock past one poll interval."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=DEFAULT_SCAN_INTERVAL + 1))
    await hass.async_block_till_done()


class TestAsyncSetupEntry:
    def test_expected_states_cover_every_description(self) -> None:
        assert set(INVERTER_BATTERY_STATES) == {d.key for d in BATTERY_SENSORS}
        assert set(PACK_STATES) == {d.key for d in PACK_SENSORS}

    @pytest.mark.parametrize(("key", "expected"), INVERTER_BATTERY_STATES.items())
    async def test_creates_battery_sensor_on_the_inverter(
        self, hass: HomeAssistant, entry: MockConfigEntry, key: str, expected: str
    ) -> None:
        assert state_of(hass, INVERTER_SERIAL, key) == expected

    @pytest.mark.parametrize(("key", "expected"), PACK_STATES.items())
    async def test_creates_sensor_for_the_pack(
        self, hass: HomeAssistant, entry: MockConfigEntry, key: str, expected: str
    ) -> None:
        assert state_of(hass, PACK_SERIAL, key) == expected

    async def test_keeps_the_existing_inverter_sensors(
        self, hass: HomeAssistant, entry: MockConfigEntry
    ) -> None:
        assert state_of(hass, INVERTER_SERIAL, "pv_power") == "0"
        assert state_of(hass, INVERTER_SERIAL, "output_apparent_power") == "22"

    async def test_registers_the_pack_as_its_own_device(
        self, hass: HomeAssistant, entry: MockConfigEntry
    ) -> None:
        devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        names_by_serial = {device.serial_number: device.name for device in devices}

        assert names_by_serial == {
            INVERTER_SERIAL: "Felicity Inverter",
            PACK_SERIAL: "Felicity Battery 1",
        }

    async def test_creates_no_pack_sensors_without_pack_answer(
        self, hass: HomeAssistant, stick: AsyncMock
    ) -> None:
        stick.async_get_realtime.return_value = snapshot(with_pack=False)
        await setup_entry(hass)

        assert state_of(hass, INVERTER_SERIAL, "battery_soc") == "24.0"
        assert state_of(hass, PACK_SERIAL, "soc") is None

    async def test_adds_pack_sensors_when_the_pack_answers_after_setup(
        self, hass: HomeAssistant, stick: AsyncMock
    ) -> None:
        stick.async_get_realtime.return_value = snapshot(with_pack=False)
        await setup_entry(hass)
        stick.async_get_realtime.return_value = snapshot()
        await poll(hass)
        await poll(hass)

        entities = er.async_get(hass).entities.values()
        pack_keys = [e.unique_id for e in entities if e.unique_id.startswith(PACK_SERIAL)]
        assert state_of(hass, PACK_SERIAL, "soc") == "24.0"
        assert len(pack_keys) == len(PACK_SENSORS)

    async def test_creates_no_battery_sensors_when_inverter_reports_no_battery(
        self, hass: HomeAssistant, stick: AsyncMock
    ) -> None:
        answer = snapshot(with_pack=False)
        del answer.inverter["Batt"]
        stick.async_get_realtime.return_value = answer
        await setup_entry(hass)

        assert state_of(hass, INVERTER_SERIAL, "pv_power") == "0"
        assert state_of(hass, INVERTER_SERIAL, "battery_soc") is None


class TestFelicityBatterySensor:
    async def test_follows_the_pack_values_of_the_next_poll(
        self, hass: HomeAssistant, entry: MockConfigEntry, stick: AsyncMock
    ) -> None:
        charging = snapshot()
        charging.batteries[PACK_SERIAL]["BattList"] = [[53120, None], [245, None]]
        charging.batteries[PACK_SERIAL]["BatsocList"] = [[2550, 1000, 100000]]
        stick.async_get_realtime.return_value = charging
        await poll(hass)

        assert state_of(hass, PACK_SERIAL, "voltage") == "53.12"
        assert state_of(hass, PACK_SERIAL, "current") == "24.5"
        assert state_of(hass, PACK_SERIAL, "soc") == "25.5"

    async def test_turns_unavailable_while_the_pack_stops_answering(
        self, hass: HomeAssistant, entry: MockConfigEntry, stick: AsyncMock
    ) -> None:
        stick.async_get_realtime.return_value = snapshot(with_pack=False)
        await poll(hass)

        assert state_of(hass, PACK_SERIAL, "soc") == STATE_UNAVAILABLE
        assert state_of(hass, INVERTER_SERIAL, "battery_soc") == "24.0"

        stick.async_get_realtime.return_value = snapshot()
        await poll(hass)

        assert state_of(hass, PACK_SERIAL, "soc") == "24.0"

    async def test_reports_unknown_for_a_field_the_pack_omits(
        self, hass: HomeAssistant, entry: MockConfigEntry, stick: AsyncMock
    ) -> None:
        partial = snapshot()
        del partial.batteries[PACK_SERIAL]["BMaxMin"]
        partial.batteries[PACK_SERIAL]["BattList"] = [[51840, None], [None, None]]
        stick.async_get_realtime.return_value = partial
        await poll(hass)

        assert state_of(hass, PACK_SERIAL, "max_cell_voltage") == "unknown"
        assert state_of(hass, PACK_SERIAL, "current") == "unknown"
        assert state_of(hass, PACK_SERIAL, "voltage") == "51.84"


