"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.felicity_inverter.const import DEFAULT_PORT, DOMAIN

from .common import INVERTER_SERIAL, snapshot
from .conftest import STICK_HOST


class TestAsyncStepUser:
    async def test_uses_the_inverter_serial_when_a_pack_answers_too(
        self, hass: HomeAssistant
    ) -> None:
        user_input = {CONF_HOST: STICK_HOST, CONF_PORT: DEFAULT_PORT}
        with (
            patch(
                "custom_components.felicity_inverter.config_flow.FelicityClient.async_get_realtime",
                return_value=snapshot(),
            ),
            patch("custom_components.felicity_inverter.async_setup_entry", return_value=True),
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": SOURCE_USER}, data=user_input
            )

        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["title"] == f"Felicity {INVERTER_SERIAL}"
        assert result["result"].unique_id == INVERTER_SERIAL
        assert result["data"] == user_input
