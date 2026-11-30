# Health Connect MCP

A read-only Model Context Protocol (MCP) server that lets ChatGPT query health and fitness data exposed through the **Google Health API**.

The intended experience is simple: connect this server to ChatGPT once, authorize your Google account, then ask questions such as:

- How many steps did I take yesterday?
- Summarise my sleep over the last 30 days.
- Show my resting heart-rate and HRV trends.
- Compare activity and sleep between two weeks.
- Which metrics and source apps are contributing data?

## Important architecture decision

This project integrates with the **cloud Google Health API** at `https://health.googleapis.com/v4`. It does not read the Android Health Connect database directly, and it does not require a companion Android application.

Google documents the Google Health API as the next generation of the Fitbit Web API. Its `google-sources` data-source family includes first-party Google data, manually logged data, and data from Health Connect. Third-party app/device data is available only when that partner app actually shares it with Google Health and the relevant metric is exposed by the API.

**Do not assume every Health Connect record or every manufacturer-specific score is available through the Google Health API.** The first integration test must verify that the signed-in Google account can retrieve the user's actual NoiseFit/Noise REP records. Manufacturer-specific scores (for example, a proprietary recovery or effort score) may not map to a standard Google Health data type.

References:
- [Google Health API](https://developers.google.com/health/)
- [Google Health API REST reference](https://developers.google.com/health/reference/rest)
- [Data types and OAuth scopes](https://developers.google.com/health/data-types)
- [Google Health third-party app connections](https://support.google.com/googlehealth/answer/14236613)
- [OpenAI custom MCP servers](https://developers.openai.com/api/docs/guides/custom-mcp-server)

## Architecture

```text
Wearable / manufacturer app
        |
        | partner integration / Health Connect sync
        v
Google Health account
        |
        | Google OAuth 2.0 + Google Health API (REST)
        v
health-connect-mcp (remote MCP server)
        |
        | Streamable HTTP + OAuth 2.1 for ChatGPT
        v
ChatGPT (web)
```

No PostgreSQL and no copy of the user's health history are required. The server queries Google Health on demand. A small durable encrypted token store is still required to retain the Google refresh token and MCP authorization state; this is credential storage, not health-data storage.

## Planned read-only tools

- `health_connection_status` — verify Google account/API access and report enabled data capabilities.
- `list_available_metrics` — list the metrics supported by this server and their Google OAuth scopes.
- `get_health_data` — retrieve a metric for a date range, with source-family filtering where supported.
- `get_daily_summary` — retrieve daily rollups for activity and other supported metrics.
- `get_sleep_history` — retrieve sleep sessions (sleep has special source reconciliation/filtering behaviour).
- `get_health_overview` — fetch a bounded set of common metrics for a period.
- `compare_periods` — compare two periods using source data returned by Google Health.

All tools are read-only. No write, update, or delete operations are exposed.

## Google Health API data-source behaviour

The default data source family is `users/me/dataSourceFamilies/all-sources`. For metrics where the caller has the required read-only scope, the connector should prefer `users/me/dataSourceFamilies/google-sources` to include Google first-party sources, manually logged data, and Health Connect data while excluding unrelated external source families.

Google documents that source-family filtering is not supported for `sleep`, `food`, and `food-measurement-unit`; the connector must not send `dataSourceFamily` for those types. Sleep must be handled according to the Google API's sleep reconciliation guidance.

## Security and privacy

- Request only read-only Google Health scopes.
- Never log access tokens, refresh tokens, health payloads, or personally identifying health data.
- Do not persist health records.
- Encrypt refresh tokens at rest; keep the encryption key outside the repository.
- Use ChatGPT's MCP OAuth authorization flow (authorization code + PKCE); do not expose a public unauthenticated MCP endpoint.
- Validate token audience, issuer, expiry, and scopes on every protected request.
- Support account disconnect/revocation and delete stored credentials when disconnected.
- Health data is sensitive. The server provides information for wellness analysis, not diagnosis or emergency monitoring.

## Development status

This repository was empty when implementation began. The first milestone is a working, read-only Google Health API client and MCP tools. ChatGPT-compatible OAuth and production deployment must be completed before exposing the server publicly.

See [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the staged plan.

## Local development

Requirements: Python 3.11+ and a Google Cloud project with the Google Health API enabled.

1. Create a Google Cloud OAuth client for a web application.
2. Configure the Google Health API and add only the read-only scopes required by the metrics you intend to query.
3. Add your Google OAuth client credentials to a local `.env` file (never commit it).
4. Install dependencies and run the server:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn health_connect_mcp.app:app --reload
```

The exact OAuth callback URL and MCP OAuth setup will be documented once the auth provider is wired into the server. Do not deploy with development authentication.

## License

TBD.
