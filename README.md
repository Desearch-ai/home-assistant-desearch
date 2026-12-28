# Desearch for Home Assistant

Use the `desearch.search` action in a Home Assistant script or automation to find ranked web results with source URLs and optionally get a short, cited summary.

## Install from a local checkout

Use Home Assistant 2026.11.3 or later and an API key from [Desearch Console](https://console.desearch.ai/?utm_source=github&utm_medium=referral&utm_campaign=2026-12-home-assistant-desearch).

1. From the repository checkout, set `HA_CONFIG` to the Home Assistant configuration directory containing `configuration.yaml`. On Home Assistant Container, use the host directory mounted at `/config`. Run these commands for a clean install.

   ```sh
   mkdir -p "$HA_CONFIG/custom_components"
   cp -R custom_components/desearch "$HA_CONFIG/custom_components/"
   ```

2. Restart Home Assistant so it discovers the component.
3. Go to **Settings → Devices & services → Add integration**, choose **Desearch**, and enter your API key. You can configure one Desearch entry per instance. The first search checks whether the key works.

## Run an automation

In **Settings → Automations & scenes**, create a new automation and choose **Edit in YAML** from its menu. Paste the contents of [the example automation](examples/automation.yaml), save, then select **Run actions**. Look in Notifications for the source links and any available summary. The example runs manually and makes one search per run.

Use `response_variable` when calling `desearch.search` in YAML. Read `results` in ranked order. Each result has a `url` and can include a title, publication date, highlights, and page text. With `summary: true`, check for `summary` before reading its `text` or `citations`. An empty results list is valid. The response also includes Search API billing fields when present.

| Action input | Details |
| --- | --- |
| `query` | Required search text. |
| `mode` | `balanced` (default) or `fast`. |
| `count` | `10` (default), `15`, or `20`. |
| `start_date`, `end_date` | Optional inclusive publication dates in `YYYY-MM-DD` format. |
| `highlights` | Include relevant passages. Defaults to `true`. |
| `page_text` | Request full page text. Defaults to `false`. |
| `summary` | Request a short answer with citations. Defaults to `false`. |
| `include_domains`, `exclude_domains` | Optional lists of domains. Limits are 100 included and 1,200 excluded domains. Exclusions take precedence. |

[Search API reference](https://www.desearch.ai/docs/api-reference/post-search?utm_source=github&utm_medium=referral&utm_campaign=2026-12-home-assistant-desearch)

## Data and usage

Each action call sends the supplied search text and options to `https://api.desearch.ai/search` over HTTPS, with your API key in the Authorization header. The integration stores the key in the Home Assistant config entry. Protect your Home Assistant configuration and backups, and keep private information out of search queries. Setup, reconfiguration and idle operation send no search requests.

Desearch bills per result, with a minimum of 10 billed results when a search returns at least one result. Searches that return zero results are free. The optional summary has no additional charge. Check your account and current rates before scheduling repeated searches. [Desearch Pricing and Billing guide](https://www.desearch.ai/docs/guide/introduction/pricing-and-billing?utm_source=github&utm_medium=referral&utm_campaign=2026-12-home-assistant-desearch#pricing)

## Troubleshooting

- If the action is unavailable, check that Home Assistant has loaded the component and the Desearch entry is enabled.
- If Desearch rejects the key, check that it is active in Desearch Console and use **Reconfigure** from the integration entry menu to replace it.
- If the action reports insufficient credit, check your balance in Desearch Console.
- If you hit a rate limit, reduce the automation's frequency and wait before running it again.
- For timeouts or connection errors, check that Home Assistant can reach `api.desearch.ai` and check [Desearch service status](https://status.desearch.ai/). The integration makes one attempt per action call.

## Remove

Disable or edit automations and scripts that call `desearch.search`. Go to **Settings → Devices & services**, open the Desearch entry menu, and choose **Delete** to remove the entry and its stored key from Home Assistant. Delete the `custom_components/desearch` directory from the Home Assistant configuration directory and restart Home Assistant. You can revoke the key in Desearch Console if it is no longer needed.

## Artwork

The integration icon is resized from the [Desearch logo](https://raw.githubusercontent.com/Desearch-ai/mcp-desearch/a0247ba709a58d385caaccc00af5a2ae1a9ff1d8/assets/desearch-logo-400.png).
