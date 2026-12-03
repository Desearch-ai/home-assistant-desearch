"""Register the response-bearing Desearch action."""

from datetime import date

import probatio
from homeassistant.const import CONF_API_KEY
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import async_search
from .const import DOMAIN

NONEMPTY_TEXT = probatio.All(str, str.strip, probatio.Length(min=1))


def _iso_date(value: str) -> str:
    """Validate a YYYY-MM-DD date."""
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise probatio.Invalid("expected a YYYY-MM-DD date") from None
    if value != parsed.isoformat():
        raise probatio.Invalid("expected a YYYY-MM-DD date")
    return value


SEARCH_SCHEMA = probatio.Schema(
    {
        probatio.Required("query"): NONEMPTY_TEXT,
        probatio.Optional("mode"): probatio.In(("balanced", "fast")),
        probatio.Optional("count"): probatio.All(probatio.In((10, 15, 20)), int),
        probatio.Optional("start_date"): probatio.All(str, _iso_date),
        probatio.Optional("end_date"): probatio.All(str, _iso_date),
        probatio.Optional("highlights"): cv.boolean,
        probatio.Optional("page_text"): cv.boolean,
        probatio.Optional("summary"): cv.boolean,
        probatio.Optional("include_domains"): probatio.All(
            [NONEMPTY_TEXT], probatio.Length(max=100)
        ),
        probatio.Optional("exclude_domains"): probatio.All(
            [NONEMPTY_TEXT], probatio.Length(max=1200)
        ),
    }
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the search action."""

    async def handle_search(call: ServiceCall) -> ServiceResponse:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_configured"
            )
        start = call.data.get("start_date")
        end = call.data.get("end_date")
        if start and end and start > end:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_date_range"
            )
        return await async_search(
            async_get_clientsession(hass),
            entries[0].data[CONF_API_KEY],
            dict(call.data),
        )

    hass.services.async_register(
        DOMAIN,
        "search",
        handle_search,
        schema=SEARCH_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
