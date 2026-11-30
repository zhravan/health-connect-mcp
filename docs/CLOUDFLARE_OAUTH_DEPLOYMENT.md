# HealthHub Cloudflare OAuth / Google Health setup

## Infrastructure

- Worker: `health-connect-mcp`
- D1: `healthhub-auth` (APAC), ID `9ea765b0-242e-464b-89e4-893645cb8199`
- Callback configured in `wrangler.toml`: `https://health-connect-mcp.zhravann.workers.dev/oauth/google/callback`
- D1 migration: `migrations/0001_auth.sql`

The D1 schema was provisioned directly in the connected Cloudflare account. It stores OAuth client metadata, short-lived state/codes, hashed MCP bearer tokens, and encrypted Google refresh tokens. It must not store health records.

## Google Cloud actions still required

In the Google Cloud project that owns the OAuth client:

1. Confirm the OAuth client type is **Web application**.
2. Add this exact Authorized redirect URI:
   `https://health-connect-mcp.zhravann.workers.dev/oauth/google/callback`
3. Enable Google Health API v4.
4. Configure the OAuth consent screen and add the account used for testing as a test user.
5. Request the read-only scopes only:
   - `https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly`
   - `https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly`
   - `https://www.googleapis.com/auth/googlehealth.sleep.readonly`
6. Ensure the Google account is signed into Google Health and has the relevant partner app/device linked.

Do not paste credentials into GitHub or chat.

## Cloudflare secrets

Set these as Worker **secrets**, not plain-text vars:

- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`
- `TOKEN_ENCRYPTION_KEY`: base64 of exactly 32 cryptographically random bytes.

Example local generation (do not commit the output):
```bash
openssl rand -base64 32
```

The deployment config binds the existing D1 database. After secrets are configured, use Wrangler from a trusted environment:

```bash
npm ci
npx wrangler deploy
```

Do not deploy to the production route until the tests and the protocol/security checklist below pass. Use a separate staging Worker and separate Google OAuth project for integration testing.

## Current implementation limitations — do not treat as production-ready

This branch contains an initial end-to-end OAuth/MCP implementation, but the following are release blockers:

- Verify Google Health API v4 `users/me/identity` response shape and stable subject field with an authorized account. The callback currently accepts a small set of candidate fields and fails closed if none exists.
- Verify the exact ChatGPT MCP OAuth discovery, dynamic client registration, authorization, token, and resource metadata interoperability. The hand-written authorization server is not yet certified against the MCP authorization specification.
- Add origin/audience validation, strict redirect URI policy, client-registration abuse controls, per-client rate limits, OAuth error handling, revocation/disconnect, refresh-token rotation/reuse detection, and expired-row cleanup.
- Implement pagination for health data queries and validate every metric data type/filter against current Google Health API v4 reference.
- Add robust error redaction; ensure no health payloads, credentials, or tokens reach logs.
- Add tests for D1 operations, PKCE, state replay, token expiry, encryption/decryption, Google API failures, pagination, and MCP protocol negotiation.
- Verify actual NoiseFit/Noise REP source records. Google Health's support for third-party sources does not guarantee that Noise publishes each metric.

## Phase 2 validation procedure

After staging deployment and Google consent:

1. Complete Google OAuth from the MCP client's authorization flow.
2. Verify the callback stores an encrypted refresh token and the MCP token is only returned to the client.
3. Call `health_connection_status`.
4. Retrieve small 3-day samples for `steps`, `sleep`, `heart-rate`, `heart-rate-variability`, and `daily-resting-heart-rate`.
5. Inspect source metadata and compare with the Google Health UI / Noise app sync status.
6. Record unavailable data as unavailable; do not infer missing values.

No live Google Health account was authorized during implementation, so Phase 2's real-account validation remains pending.
