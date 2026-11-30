# Health Connect MCP

A read-only Model Context Protocol (MCP) server that lets ChatGPT query health and fitness data exposed through the **Google Health API**.

The intended experience is simple: connect this server to ChatGPT once, authorize your Google account, then ask questions such as:

- How many steps did I take yesterday?
- Summarise my sleep over the last 30 days.
- Show my resting heart-rate and HRV trends.
- Compare activity and sleep between two weeks.
- Which metrics and source apps are contributing data?

## Important architecture decision

This project integrates with the **cloud Google Health API** at https://health.googleapis.com/v4. It does not read the Android Health Connect database directly, and it does not require a companion Android application.

Google documents the Google Health API as the next generation of the Fitbit Web API. Its google-sources data-source family includes first-party Google data, manually logged data, and data from Health Connect. Third-party app/device data is available only when that partner app actually shares it with Google Health and the relevant metric is exposed by the API.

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

## Implemented read-only tools

- health_connection_status — verify Google Health API access with a small read probe.
- list_available_metrics — list the supported metrics and their Google OAuth scopes.
- get_health_data — retrieve a metric for an inclusive date range.
- get_sleep_history — retrieve sleep sessions without unsupported source-family filtering.
- get_health_overview — fetch a bounded set of common metrics for a period.

No write, update, or delete operations are exposed.

## Google Health API data-source behaviour

For most metrics, the connector requests users/me/dataSourceFamilies/google-sources to include Google first-party sources, manually logged data, and Health Connect data. This is a source-family selector, not a promise that every partner app publishes every metric.

Google documents that source-family filtering is not supported for sleep, food, and food-measurement-unit; the connector omits dataSourceFamily for sleep. Sleep-specific reconciliation behaviour will be added as the API integration is validated.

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

The repository was empty when implementation began. The first code milestone now includes the Google Health API client, read-only MCP tool definitions, and unit-test coverage for query construction and pagination.

**The current server is a local development build using a manually supplied short-lived Google access token. ChatGPT-compatible OAuth, durable encrypted credential storage, and production deployment are not implemented yet. Do not expose this build publicly.**

See [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the staged plan.

## Local development

Requirements: Python 3.11+ and a Google Cloud project with the Google Health API enabled.

1. Create a Google Cloud project and enable Google Health API.
2. Create a Google OAuth client and grant the read-only scopes required by the metrics you want to test.
3. Obtain a short-lived Google access token for local testing only. Do not paste it into GitHub or share it in chat.
4. Copy .env.example to .env and set GOOGLE_HEALTH_DEV_ACCESS_TOKEN.
5. Install and run:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Set GOOGLE_HEALTH_DEV_ACCESS_TOKEN in .env
python -m health_connect_mcp.server
```

The local MCP server binds to 127.0.0.1. It is intentionally not publicly reachable until MCP OAuth and Google token handoff are complete.

## License

TBD.


## Cloudflare infrastructure status (2026-11-30)

A Cloudflare D1 database named `healthhub-auth` has been provisioned in APAC for OAuth client registrations, short-lived authorization state/codes, hashed MCP bearer tokens, and encrypted Google refresh tokens. The database schema has been initialized. It is intended to store credentials and authorization metadata only; health records remain queried on demand.

The currently deployed Worker is still the fail-closed Python scaffold. The D1 database is not yet bound to that Worker, and the TypeScript OAuth/MCP implementation has not yet been deployed. Do not treat the service as ready for ChatGPT connection or public use.
