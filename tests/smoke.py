"""Exercise Desearch on a clean Home Assistant Container instance."""

import argparse
import asyncio
import io
import json
import logging
import secrets
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

import probatio
from aiohttp import ClientTimeout, web
from homeassistant.bootstrap import async_setup_hass
from homeassistant.components.persistent_notification import (
    _async_get_or_create_notifications,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.runner import RuntimeConfig

QUERY = {"query": "Home Assistant release notes"}
SOURCE = "https://www.home-assistant.io/blog/"
SOURCE_2 = "https://www.home-assistant.io/docs/"
FIXTURE = {
    "results": [
        {"url": SOURCE, "title": "Release notes", "highlights": ["A release note."]},
        {"url": SOURCE_2, "title": "Documentation", "page_text": None},
    ],
    "summary": {
        "text": "Read the release notes [1].",
        "citations": [{"index": 1, "url": SOURCE, "title": "Release notes"}],
    },
    "cost_usd": 0.003,
    "usage_count": 10,
    "service": "search",
    "currency": "USD",
}


async def configure(hass: HomeAssistant, key: str):
    flow = hass.config_entries.flow
    step = await flow.async_init("desearch", context={"source": "user"})
    assert step["type"] == FlowResultType.FORM
    selector = next(iter(step["data_schema"].schema.values()))
    assert selector.serialize()["selector"]["text"]["type"] == "password"
    invalid = await flow.async_configure(step["flow_id"], {"api_key": " "})
    assert invalid["errors"] == {"api_key": "invalid_key"}
    configured = await flow.async_configure(step["flow_id"], {"api_key": key})
    assert configured["type"] == FlowResultType.CREATE_ENTRY
    assert hass.config_entries.async_loaded_entries("desearch")
    duplicate = await flow.async_init("desearch", context={"source": "user"})
    assert duplicate["reason"] == "single_instance_allowed"
    return configured["result"]


async def search(hass: HomeAssistant, data: dict, *, with_response: bool = True):
    return await hass.services.async_call(
        "desearch", "search", data, blocking=True, return_response=with_response
    )


async def expect_error(hass: HomeAssistant, data: dict, expected: str) -> str:
    try:
        await search(hass, data)
    except probatio.Invalid as error:
        assert expected == "invalid_input"
        return "".join(traceback.format_exception(error))
    except HomeAssistantError as error:
        assert error.translation_key == expected
        return "".join(traceback.format_exception(error))
    raise AssertionError(f"Missing error: {expected}")


async def fixture_smoke(hass: HomeAssistant, logs: io.StringIO) -> None:
    from custom_components.desearch import api

    canary = f"invalid-{secrets.token_hex(16)}"
    replacement = f"invalid-{secrets.token_hex(16)}"
    requests = []
    status = 200
    response_body = FIXTURE

    async def handle_request(request: web.Request) -> web.Response:
        requests.append((await request.json(), request.headers.get("Authorization")))
        if status == 408:
            await asyncio.sleep(0.2)
        if status == 302:
            return web.Response(status=status, headers={"Location": "/unexpected"})
        if isinstance(response_body, str):
            return web.Response(text=response_body, content_type="application/json")
        return web.json_response(response_body, status=status)

    app = web.Application()
    app.router.add_post("/search", handle_request)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    fixture_url = f"http://127.0.0.1:{runner.addresses[0][1]}/search"
    errors = []
    responses = []
    try:
        with patch.object(api, "SEARCH_URL", fixture_url):
            entry = await configure(hass, canary)
            assert not requests
            assert canary not in logs.getvalue()
            print(
                "PASS config flow masks input, makes zero requests and permits one entry"
            )

            responses.append(await search(hass, QUERY))
            assert requests == [(QUERY, canary)]
            assert responses[-1]["results"] == FIXTURE["results"]
            assert "summary" not in responses[-1]
            print("PASS ranked URLs, exact request body and raw Authorization header")
            print("Fixture response:", json.dumps(responses[-1], sort_keys=True))

            extra_fields = {
                "mode": "balanced",
                "count": 15,
                "summary": True,
                "highlights": False,
                "page_text": True,
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
                "include_domains": ["home-assistant.io"],
                "exclude_domains": ["example.com"],
            }
            responses.append(await search(hass, QUERY | extra_fields))
            assert requests[-1] == (QUERY | extra_fields, canary)
            assert responses[-1] == FIXTURE
            print("PASS all optional request fields and cited summary")
            print(
                "Fixture response with summary:",
                json.dumps(responses[-1], sort_keys=True),
            )

            await hass.services.async_call(
                "automation",
                "trigger",
                {"entity_id": "automation.find_home_assistant_release_notes"},
                blocking=True,
            )
            notifications = _async_get_or_create_notifications(hass)
            messages = [
                notification["message"] for notification in notifications.values()
            ]
            assert any(
                FIXTURE["summary"]["text"] in msg and SOURCE in msg for msg in messages
            )
            assert len(requests) == 3
            print("PASS README automation rendered a summary and source URLs")

            for bad_request in (
                {},
                {"query": "  "},
                QUERY | {"count": 11},
                QUERY | {"mode": "other"},
                QUERY | {"start_date": "2026-02-30"},
                QUERY | {"exclude_domains": ["example.com"] * 1201},
                QUERY | {"include_domains": ["example.com"] * 101},
                QUERY | {"api_key": "unexpected"},
            ):
                errors.append(await expect_error(hass, bad_request, "invalid_input"))
            reversed_dates = QUERY | {
                "start_date": "2026-12-01",
                "end_date": "2026-11-30",
            }
            errors.append(
                await expect_error(hass, reversed_dates, "invalid_date_range")
            )
            try:
                await search(hass, QUERY, with_response=False)
            except (HomeAssistantError, probatio.Invalid):
                pass
            else:
                raise AssertionError("An invocation missing response_variable ran")
            assert len(requests) == 3
            print("PASS invalid input and missing response variable made zero requests")

            for status, error_key in (
                (401, "invalid_auth"),
                (403, "invalid_auth"),
                (429, "rate_limited"),
                (402, "payment_required"),
                (503, "request_failed"),
                (302, "request_failed"),
            ):
                response_body = {"detail": canary}
                before = len(requests)
                errors.append(await expect_error(hass, QUERY, error_key))
                assert len(requests) == before + 1
                print(f"PASS fixture HTTP {status} gives {error_key} with one attempt")

            status = 200
            for response_body in (
                f"invalid-json-{canary}",
                {"results": [{"title": canary}]},
            ):
                errors.append(await expect_error(hass, QUERY, "invalid_response"))
            status = 408
            with patch.object(api, "SEARCH_TIMEOUT", ClientTimeout(total=0.05)):
                errors.append(await expect_error(hass, QUERY, "timeout"))
            print("PASS malformed response, missing source URL and timeout")

            before = len(requests)
            updated = await hass.config_entries.flow.async_init(
                "desearch",
                context={"source": "reconfigure", "entry_id": entry.entry_id},
            )
            result = await hass.config_entries.flow.async_configure(
                updated["flow_id"], {"api_key": replacement}
            )
            assert result["reason"] == "reconfigure_successful"
            await hass.async_block_till_done()
            assert len(requests) == before
            status, response_body = 403, {"detail": replacement}
            errors.append(await expect_error(hass, QUERY, "invalid_auth"))
            assert requests[-1] == (QUERY, replacement)
            print("PASS rotation is local and the next action uses only the new key")
    finally:
        await runner.cleanup()

    with patch.object(api, "SEARCH_URL", fixture_url):
        errors.append(await expect_error(hass, QUERY, "connection_failed"))
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_entries("desearch")
        errors.append(await expect_error(hass, QUERY, "not_configured"))
    print("PASS connection failure and removal")

    for key in (canary, replacement):
        assert key not in "".join(errors)
        assert key not in logs.getvalue()
        assert key not in json.dumps(responses)
    print("PASS canaries absent from errors, logs and service responses")


async def live_smoke(hass: HomeAssistant, logs: io.StringIO) -> None:
    print("Home Assistant is ready for the live check", flush=True)
    key = sys.stdin.read().strip()
    assert key, "Provide an authorized QA API key on standard input"
    entry = await configure(hass, key)
    try:
        print("Calling the live Search API once", flush=True)
        response = await search(
            hass,
            QUERY
            | {
                "mode": "fast",
                "count": 10,
                "summary": True,
                "include_domains": ["home-assistant.io"],
            },
        )
        assert response["results"]
        assert key not in json.dumps(response)
        print(
            "Live HTTP 200 Search API action:",
            json.dumps(
                {
                    "results": [
                        {"url": result["url"]} for result in response["results"]
                    ],
                    "citations": [
                        {"index": citation["index"], "url": citation["url"]}
                        for citation in response.get("summary", {}).get("citations", [])
                    ],
                    "cost_usd": response.get("cost_usd"),
                    "usage_count": response.get("usage_count"),
                    "currency": response.get("currency"),
                }
            ),
        )
    finally:
        await hass.config_entries.async_remove(entry.entry_id)
        assert key not in logs.getvalue(), "Key was found in captured logs"


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("/config"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--removed", action="store_true")
    args = parser.parse_args()

    hass = await async_setup_hass(
        RuntimeConfig(config_dir=str(args.config), skip_pip=True, log_no_color=True)
    )
    assert hass is not None
    await hass.async_start()
    logs = io.StringIO()
    logger = logging.getLogger()
    handler = logging.StreamHandler(logs)
    logger.addHandler(handler)
    try:
        if args.removed:
            assert not hass.config_entries.async_entries("desearch")
            assert not hass.services.has_service("desearch", "search")
            print("PASS restart after removal has no Desearch entry or action")
        elif args.live:
            await live_smoke(hass, logs)
        else:
            await fixture_smoke(hass, logs)
    finally:
        logger.removeHandler(handler)
        await hass.async_stop()


if __name__ == "__main__":
    asyncio.run(main())
