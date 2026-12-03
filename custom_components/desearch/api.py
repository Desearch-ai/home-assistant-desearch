"""Call the Desearch Search API with the configured key."""

from typing import Any

import probatio
from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.core import ServiceResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

SEARCH_URL = "https://api.desearch.ai/search"
SEARCH_TIMEOUT = ClientTimeout(total=45)
OPTIONAL_TEXT = probatio.Any(str, None)
RESULT_SCHEMA = {
    probatio.Required("url"): cv.url,
    probatio.Optional("title"): OPTIONAL_TEXT,
    probatio.Optional("published_date"): OPTIONAL_TEXT,
    probatio.Optional("highlights"): probatio.Any([str], None),
    probatio.Optional("page_text"): OPTIONAL_TEXT,
}
SUMMARY_SCHEMA = {
    probatio.Required("text"): str,
    probatio.Required("citations"): [
        {
            probatio.Required("index"): int,
            probatio.Required("url"): cv.url,
            probatio.Optional("title"): OPTIONAL_TEXT,
        }
    ],
}
RESPONSE_SCHEMA = probatio.Schema(
    {
        probatio.Required("results"): [RESULT_SCHEMA],
        probatio.Optional("summary"): probatio.Any(SUMMARY_SCHEMA, None),
        probatio.Optional("cost_usd"): probatio.Any(int, float),
        probatio.Optional("usage_count"): int,
        probatio.Optional("service"): str,
        probatio.Optional("currency"): str,
    },
    extra=probatio.REMOVE_EXTRA,
)


async def async_search(
    session: ClientSession, key: str, request: dict[str, Any]
) -> ServiceResponse:
    """Return ranked results, optional cited summary and billing metadata."""
    try:
        async with session.post(
            SEARCH_URL,
            headers={"Authorization": key},
            json=request,
            timeout=SEARCH_TIMEOUT,
            allow_redirects=False,
        ) as response:
            if response.status in (401, 403):
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="invalid_auth"
                )
            if response.status == 429:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="rate_limited"
                )
            if response.status == 402:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="payment_required"
                )
            if response.status != 200:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="request_failed",
                    translation_placeholders={"status": str(response.status)},
                )
            result = RESPONSE_SCHEMA(await response.json())
    except TimeoutError:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="timeout"
        ) from None
    except (probatio.Invalid, ValueError):
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="invalid_response"
        ) from None
    except ClientError:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="connection_failed"
        ) from None

    if not request.get("summary") or result.get("summary") is None:
        result.pop("summary", None)
    return result
