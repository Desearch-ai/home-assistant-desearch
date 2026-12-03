"""Set up and replace a Desearch API key."""

from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import DOMAIN

KEY_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
    }
)


class DesearchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure Desearch with an API key."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect a key without running a billable search."""
        return self._process_input("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace the stored key."""
        return self._process_input("reconfigure", user_input)

    def _process_input(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Check that the key fits in an Authorization header."""
        errors = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            if key and all("!" <= char <= "~" for char in key):
                data = {CONF_API_KEY: key}
                if step_id == "reconfigure":
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data=data
                    )
                return self.async_create_entry(title="Desearch", data=data)
            errors[CONF_API_KEY] = "invalid_key"
        return self.async_show_form(
            step_id=step_id, data_schema=KEY_SCHEMA, errors=errors
        )
