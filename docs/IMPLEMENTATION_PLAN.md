# Implementation plan

## Product contract

A user connects a Google account to this remote MCP server from ChatGPT. The server reads the user's Google Health API data on demand and returns structured records to ChatGPT for interpretation.

Non-goals:
- No Android companion application.
- No direct Bluetooth or wearable-device integration.
- No PostgreSQL or health-record warehouse.
- No local copy of historical health records.
- No write access to the Google Health API.
- No medical diagnosis or treatment recommendations.

A small encrypted credential store is required for OAuth refresh/session material. It stores credentials only, never health records.

## Milestone 0 — Repository foundation (started)

- [x] Create Python package structure and dependency manifest.
- [x] Add stateless Google Health API v4 REST client.
- [x] Add pagination, bounded queries, source-family filtering, and sanitised API errors.
- [x] Add read-only MCP tool definitions.
- [x] Add unit tests for date filters, pagination, source filtering, and auth errors.
- [ ] Run CI and fix any failures.
- [ ] Verify actual API response shapes with an authorized Google Health test account.

## Milestone 1 — Google Health API access validation

1. Create a Google Cloud project.
2. Enable Google Health API v4.
3. Create an OAuth 2.0 Web application client.
4. Configure the OAuth consent screen and test-user allowlist.
5. Request only read-only scopes:
   - googlehealth.activity_and_fitness.readonly
   - googlehealth.health_metrics_and_measurements.readonly
   - googlehealth.sleep.readonly
6. Authorize the Google account containing the NoiseFit/Noise REP data.
7. Call the API for steps, sleep, heart rate, HRV, resting heart rate, distance, and weight.
8. Confirm which records carry a source identifier for NoiseFit/Noise REP and which are returned by the google-sources family.
9. Record unsupported metrics as unavailable; never fabricate or derive a proprietary score from unrelated measurements.

**Exit criteria:** at least one real metric from the user's Google Health account is returned by the v4 API, and the returned source metadata is inspected.

## Milestone 2 — OAuth for ChatGPT

The MCP endpoint must implement the MCP authorization specification and ChatGPT's supported OAuth authorization-code + PKCE flow.

Preferred implementation:
- FastMCP OAuth proxy with Google as the upstream provider.
- Google Health read-only scopes requested during upstream consent.
- ChatGPT receives a server-issued MCP token, not a raw Google access token.
- MCP tool execution resolves the linked Google credential server-side.
- Durable encrypted token storage for refresh credentials and OAuth state.
- No health payloads stored in that credential store.

Security requirements:
- Validate issuer, audience, expiry, PKCE, redirect URI, and scopes.
- Keep client secret and token-encryption key in deployment secrets.
- Use HTTPS only outside local development.
- Redact authorization headers and tokens from logs.
- Provide account revocation/disconnect behaviour.
- Do not expose the current development-token mode on a public interface.

## Milestone 3 — Data coverage and query tools

- [x] Generic metric retrieval tool.
- [x] Sleep-specific tool with source-family filtering omitted.
- [x] Multi-metric overview tool.
- [ ] Add metric catalogue metadata (record type, scope, filter field, supported operations).
- [ ] Add dedicated daily rollup tools for metrics with rollup support.
- [ ] Add pagination continuation controls for long histories.
- [ ] Add source attribution to every response where provided by Google.
- [ ] Add timezone-aware civil-day boundaries.
- [ ] Add request budget/rate-limit handling with exponential backoff for 429/5xx.
- [ ] Add a list_connected_sources tool if the Google Health API exposes source metadata for the signed-in user.

## Milestone 4 — ChatGPT connection and deployment

1. Deploy the MCP server to a public HTTPS endpoint.
2. Configure Google OAuth redirect URI to the server's fixed callback URL.
3. Configure FastMCP's OAuth callback, token signing key, and encrypted storage.
4. Connect the remote MCP server from ChatGPT web using developer mode/custom MCP app.
5. Verify that ChatGPT completes OAuth and that tools can read the Google Health account.
6. Test representative natural-language questions.
7. Confirm mobile limitation: custom MCP connections are currently managed/used through ChatGPT web; don't promise native Android-app access until OpenAI changes availability.

## Milestone 5 — Quality and safety

- Automated unit and integration tests.
- Google API response fixtures with personally identifying values removed.
- Strict date-range and page-count bounds.
- Per-metric scope enforcement.
- No writes/deletes in the MCP tool catalogue.
- Clear empty-data vs permission-denied vs unsupported-metric errors.
- Source attribution and data freshness in tool responses.
- Health disclaimer: wellness information only, not medical advice.

## Important API semantics

- Google Health API v4 endpoint: https://health.googleapis.com/v4.
- For most metrics, dataSourceFamily=users/me/dataSourceFamilies/google-sources includes first-party Google data, manually logged data, and Health Connect records.
- Do not send dataSourceFamily for sleep, food, or food-measurement-unit; Google documents those types as unsupported for source-family filtering.
- Sleep and exercise list endpoints have a maximum page size of 25.
- List endpoints paginate using nextPageToken.
- Keep raw metric records distinct from daily rollups; do not sum overlapping source streams blindly.
- Google Health API data is only as fresh as the last sync from the partner app/device to Google Health.
