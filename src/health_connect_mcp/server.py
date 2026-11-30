from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from fastmcp import FastMCP

from health_connect_mcp.config import METRIC_SCOPES, Settings, get_settings
from health_connect_mcp.google_health import GoogleHealthAPIError, GoogleHealthClient

mcp = FastMCP(
    name="Health Connect",
    instructions=(
        "Read-only access to health and fitness records available in the user's "
        "Google Health account. Use these tools to retrieve source records and "
        "summaries. Do not infer missing measurements. Distinguish measured values "
        "from derived values and identify unavailable metrics explicitly."
    ),
)


def _client(settings: Settings | None = None) -> GoogleHealthClient:
    settings = settings or get_settings()
    token = settings.google_health_dev_access_token
    if not token:
        raise RuntimeError(
            "Google OAuth is not configured for this development build. "
            "Do not expose this server publicly until the ChatGPT OAuth proxy "
            "and upstream Google token handoff are implemented."
        )
    return GoogleHealthClient(token, settings)


def _date_range(start_date: str, end_date: str) -> tuple[date, date]:
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if end < start:
        raise ValueError("end_date must be on or after start_date")
    if (end - start).days > 365:
        raise ValueError("A single query is limited to 366 calendar days.")
    return start, end


@mcp.tool
async def health_connection_status() -> dict[str, Any]:
    """Check whether the configured Google Health API credential can read data.

    This performs a small, recent steps query. An empty result means the API
    request succeeded but no matching steps were returned; it does not mean
    that the account is disconnected.
    """
    today = date.today()
    client = _client()
    try:
        result = await client.get_data_points(
            "steps", today - timedelta(days=2), today, page_size=10, max_pages=1
        )
        return {
            "connected": True,
            "api": "Google Health API v4",
            "probe_metric": "steps",
            "probe_records": result["count"],
            "note": "A successful API response verifies access, not device coverage.",
        }
    finally:
        await client.aclose()


@mcp.tool
async def list_available_metrics() -> list[dict[str, str]]:
    """List metrics supported by this connector and their required Google scopes.

    A listed metric may still return no records if the connected device or
    partner app does not publish that metric to the Google Health account.
    """
    return [
        {
            "metric": metric,
            "required_scope": scope,
            "availability": "Depends on the data sources connected to Google Health",
        }
        for metric, scope in sorted(METRIC_SCOPES.items())
    ]


@mcp.tool
async def get_health_data(
    metric: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Retrieve raw health records for a metric and inclusive ISO date range.

    Supported metrics include steps, distance, active-energy-burned, exercise,
    heart-rate, heart-rate-variability, daily-heart-rate-variability,
    daily-resting-heart-rate, oxygen-saturation, daily-respiratory-rate,
    sleep, and weight. Results include source metadata where Google provides it.
    """
    start, end = _date_range(start_date, end_date)
    client = _client()
    try:
        return await client.get_data_points(metric, start, end)
    finally:
        await client.aclose()


@mcp.tool
async def get_sleep_history(
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Retrieve sleep sessions for an inclusive ISO date range.

    Sleep is queried without dataSourceFamily because Google does not support
    source-family filtering for the sleep data type.
    """
    start, end = _date_range(start_date, end_date)
    client = _client()
    try:
        return await client.get_data_points("sleep", start, end)
    finally:
        await client.aclose()


@mcp.tool
async def get_health_overview(
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Fetch daily-scale activity, sleep, resting heart, HRV, and weight metrics.

    Raw heart-rate samples can be very high volume, so use get_health_data with
    a narrower range when intraday heart-rate detail is needed. Missing or
    unsupported metric data is returned as an individual error.
    """
    start, end = _date_range(start_date, end_date)
    metrics = [
        "steps",
        "distance",
        "active-energy-burned",
        "sleep",
        "daily-resting-heart-rate",
        "daily-heart-rate-variability",
        "weight",
    ]

    async def fetch_one(client: GoogleHealthClient, metric: str) -> dict[str, Any]:
        try:
            return await client.get_data_points(metric, start, end)
        except (GoogleHealthAPIError, ValueError) as exc:
            return {"metric": metric, "error": str(exc)}

    client = _client()
    try:
        results = await asyncio.gather(
            *(fetch_one(client, metric) for metric in metrics)
        )
        return {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "metrics": {item["metric"]: item for item in results},
        }
    finally:
        await client.aclose()


if __name__ == "__main__":
    # Local-only development transport. Public deployments must configure
    # ChatGPT-compatible OAuth before binding to a public interface.
    mcp.run(transport="http", host="127.0.0.1", port=8000)
