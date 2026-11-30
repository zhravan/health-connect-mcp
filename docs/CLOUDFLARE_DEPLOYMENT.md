# Cloudflare Workers deployment

This repository uses **Python Workers** (not a Node.js rewrite). Cloudflare's
Python runtime supports Python code and ASGI integration, but the current
application is not production-ready: the MCP server still expects a
development Google access token and does not yet implement per-user Google
OAuth token exchange, ChatGPT MCP OAuth, or durable encrypted credentials.

## Current deployment state

The files in this directory establish the Worker project and a fail-closed
entrypoint. Until the OAuth milestone is implemented, requests return a
non-sensitive 503/501 response and do not expose the development-token server.

Do not set `MCP_PUBLIC_ACCESS_ENABLED=true` on a public Worker yet.

## Prerequisites

- Cloudflare account with Workers enabled.
- Node.js (LTS) and `uv`.
- A Cloudflare API token with permission to deploy Workers scripts.
- GitHub repository environment named `production`.

## Local validation

```bash
uv sync --project cloudflare
uv run --project cloudflare pywrangler dev
```

## Deploy manually

```bash
uv sync --project cloudflare
CLOUDFLARE_ACCOUNT_ID="<account-id>" uv run --project cloudflare pywrangler deploy
```

Authenticate Wrangler using `CLOUDFLARE_API_TOKEN` in the environment.

## GitHub Actions deployment

Create a GitHub Environment named `production` and add these environment
secrets:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

The deployment workflow runs lint/tests before deployment. It fails clearly
when either secret is missing. It deploys the fail-closed scaffold only; it
does not turn on public MCP access.

## Persistent OAuth storage design

Use a Durable Object with SQLite-backed storage for per-user OAuth grants,
authorization codes, PKCE verifier state, refresh tokens, and revocation
metadata. Encrypt Google refresh tokens before writing them; keep the
encryption key as a Worker secret. Do not put access/refresh tokens in KV
without a documented consistency and encryption strategy. Do not store health
records.

## Google OAuth redirect URI

Do not register a guessed redirect URI in Google Cloud Console yet. The exact
callback route must be selected by and tested with the eventual upstream
Google OAuth implementation. The Google OAuth callback is separate from the
redirect URI ChatGPT uses for the MCP authorization server.
