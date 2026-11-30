from datetime import date

import httpx
import pytest

from health_connect_mcp.config import Settings
from health_connect_mcp.google_health import (
    GoogleHealthAPIError,
    GoogleHealthClient,
    build_time_filter,
)


def test_build_interval_filter_uses_inclusive_end_date() -> None:
    value = build_time_filter(
        "steps", date(2026, 11, 1), date(2026, 11, 2)
    )
    assert value == (
        'steps.interval.start_time >= "2026-11-01T00:00:00Z" AND '
        'steps.interval.start_time < "2026-11-03T00:00:00Z"'
    )


def test_build_daily_filter_uses_civil_dates() -> None:
    value = build_time_filter(
        "daily-heart-rate-variability",
        date(2026, 11, 1),
        date(2026, 11, 7),
    )
    assert value == (
        'dailyHeartRateVariability.date >= "2026-11-01" AND '
        'dailyHeartRateVariability.date < "2026-11-08"'
    )


def test_build_exercise_filter_uses_civil_dates() -> None:
    value = build_time_filter(
        "exercise", date(2026, 11, 1), date(2026, 11, 2)
    )
    assert value == (
        'exercise.interval.civil_start_time >= "2026-11-01" AND '
        'exercise.interval.civil_start_time < "2026-11-03"'
    )


def test_build_filter_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="end_date"):
        build_time_filter("steps", date(2026, 11, 2), date(2026, 11, 1))


@pytest.mark.asyncio
async def test_get_data_points_paginates_and_uses_google_sources() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.params.get("pageToken") == "page-2":
            return httpx.Response(200, json={"dataPoints": [{"id": "two"}]})
        return httpx.Response(
            200,
            json={
                "dataPoints": [{"id": "one"}],
                "nextPageToken": "page-2",
            },
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = Settings(
        _env_file=None,
        google_health_api_base_url="https://health.googleapis.com/v4",
        google_health_data_source_family="users/me/dataSourceFamilies/google-sources",
        google_health_page_size=10,
        google_health_max_pages=5,
    )
    client = GoogleHealthClient("test-token", settings, http_client=http)

    try:
        result = await client.get_data_points(
            "steps", date(2026, 11, 1), date(2026, 11, 2)
        )
    finally:
        await client.aclose()
        await http.aclose()

    assert result["count"] == 2
    assert result["truncated"] is False
    assert requests[0].url.params["dataSourceFamily"].endswith("google-sources")
    assert requests[1].url.params["pageToken"] == "page-2"
    assert all(
        request.headers["Authorization"] == "Bearer test-token"
        for request in requests
    )


@pytest.mark.asyncio
async def test_sleep_query_does_not_send_source_family() -> None:
    captured: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"dataPoints": []})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = Settings(_env_file=None)
    client = GoogleHealthClient("test-token", settings, http_client=http)
    try:
        await client.get_data_points("sleep", date(2026, 11, 1), date(2026, 11, 2))
    finally:
        await client.aclose()
        await http.aclose()

    assert "dataSourceFamily" not in captured[0].url.params


@pytest.mark.asyncio
async def test_unauthorized_response_is_sanitized() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "private provider detail"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = GoogleHealthClient("expired-token", Settings(_env_file=None), http_client=http)
    try:
        with pytest.raises(GoogleHealthAPIError, match="Reconnect your Google account"):
            await client.get_profile()
    finally:
        await client.aclose()
        await http.aclose()
