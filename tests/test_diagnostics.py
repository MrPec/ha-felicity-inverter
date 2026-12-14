"""Tests for the diagnostics download."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant

from custom_components.felicity_inverter.diagnostics import (
    async_get_config_entry_diagnostics,
)


class TestAsyncGetConfigEntryDiagnostics:
    async def test_includes_packs_with_every_serial_redacted(
        self, hass: HomeAssistant, entry: MockConfigEntry
    ) -> None:
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)

        assert diagnostics["realtime"]["DevSN"] == REDACTED
        assert len(diagnostics["batteries"]) == 1
        pack = diagnostics["batteries"][0]
        assert (pack["DevSN"], pack["InvSN"], pack["wifiSN"]) == (REDACTED, REDACTED, REDACTED)
        assert pack["BatsocList"] == [[2400, 1000, 100000]]
