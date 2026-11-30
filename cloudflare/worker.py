"""Cloudflare Python Worker entrypoint.

This is intentionally a deployment scaffold. Do not enable public access until
the MCP OAuth authorization-code + PKCE flow and encrypted token persistence
are implemented and tested.
"""

from workers import WorkerEntrypoint


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        enabled = str(self.env.get("MCP_PUBLIC_ACCESS_ENABLED", "false")).lower()
        if enabled != "true":
            return self._response(
                503,
                {
                    "error": "service_not_ready",
                    "message": (
                        "The MCP service is not publicly enabled. Complete "
                        "ChatGPT OAuth and encrypted credential storage first."
                    ),
                },
            )

        # The current FastMCP server relies on its own ASGI/HTTP transport and
        # reads a development-token environment variable. It is deliberately
        # not mounted here as a public endpoint until per-user OAuth token
        # resolution is implemented.
        return self._response(
            501,
            {
                "error": "oauth_not_implemented",
                "message": (
                    "Cloudflare Worker deployment is configured, but the "
                    "production MCP/OAuth adapter has not been implemented."
                ),
            },
        )

    @staticmethod
    def _response(status, payload):
        import json

        return Response(
            json.dumps(payload),
            status=status,
            headers={"content-type": "application/json; charset=utf-8"},
        )


from workers import Response
