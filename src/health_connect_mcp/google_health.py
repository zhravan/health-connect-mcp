from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any
from urllib.parse import quote

import httpx

from health_connect_mcp.config import METRIC_FILTER_FIELDS, Settings


class GoogleHealthAPIError(RuntimeError):
    """Safe, user-facing Google Health API error."""


def _utc_boundary(value: date, *, end: bool = False) -> str:
    boundary = datetime.combine(
        value,
        time.max if end else time.min,
        tzinfo=timezone.utc,
    )
    return boundary.isoformat(timespec="seconds").replace("+00:00", "Z")


def build_time_filter(metric: str, start_date: date, end_date: date) -> str:
    """Build a Google AIP-160 time filter for an inclusive date range."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")

    field = METRIC_FILTER_FIELDS.get(metric)
    if field is None:
        raise ValueError(f"Unsupported metric: {metric}")

    # Google Health API uses exclusive upper bounds. Use midnight at the
    # beginning of the day after end_date to include the full end date.
    upper = datetime.combine(
        date.fromordinal(end_date.toordinal() + 1),
        time.min,
        tzinfo=timezone.utc,
    ).isoformat(timespec="seconds").replace("+00:00", "Z")

    if metric in {"daily-resting-heart-rate", "daily-heart-rate-variability",
                  "daily-respiratory-rate"}:
        lower = start_date.isoformat()
        upper = date.fromordinal(end_date.toordinal() + 1).isoformat()
    elif metric == "exercise":
        lower = start_date.isoformat()
    else:
        lower = _utc_boundary(start_date)

    return f'{field} >= "{lower}" AND {field} < "{upper}"'


class GoogleHealthClient:
    """Small stateless client for Google Health API v4."""

    def __init__(
        self,
        access_token: str,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not access_token:
            raise ValueError("A Google Health API access token is required")
        self._access_token = access_token
        self._settings = settings
        self._http = http_client or httpx.AsyncClient(
            timeout=settings.google_health_request_timeout_seconds
        )
        self._owns_http = http_client is None

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def get_profile(self) -> dict[str, Any]:
        return await self._get("/users/me/profile", {})

    async def list_paired_devices(self) -> dict[str, Any]:
        return await self._get("/users/me/pairedDevices", {"pageSize": 100})

    async def get_data_points(
        self,
        metric: str,
        start_date: date,
        end_date: date,
        *,
        page_size: int | None = None,
        max_pages: int | None = None,
    ) -> dict[str, Any]:
        if metric not in METRIC_FILTER_FIELDS:
            raise ValueError(
                f"Unsupported metric '{metric}'. "
                f"Supported: {', '.join(sorted(METRIC_FILTER_FIELDS))}"
            )

        page_size = page_size or self._settings.google_health_page_size
        max_pages = max_pages or self._settings.google_health_max_pages
        if metric in {"sleep", "exercise"}:
            page_size = min(page_size, 25)

        path = f"/users/me/dataTypes/{quote(metric, safe='-')}/dataPoints"
        query: dict[str, Any] = {
            "pageSize": page_size,
            "filter": build_time_filter(metric, start_date, end_date),
        }

        # Google documents that dataSourceFamily is not supported for sleep
        # or nutrition data types. Omit it for those types; do not send an
        # explicit all-sources/google-sources value.
        if metric not in {"sleep", "nutrition-log"}:
            query["dataSourceFamily"] = self._settings.google_health_data_source_family

        points: list[dict[str, Any]] = []
        page_count = 0
        next_page_token: str | None = None

        while page_count < max_pages:
            if next_page_token:
                query["pageToken"] = next_page_token
            response = await self._get(path, query)
            page_count += 1
            points.extend(response.get("dataPoints", []))
            next_page_token = response.get("nextPageToken") or None
            if not next_page_token:
                break

        return {
            "metric": metric,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "data_source_family": (
                None if metric in {"sleep", "nutrition-log"}
                else self._settings.google_health_data_source_family
            ),
            "data_points": points,
            "count": len(points),
            "pages_fetched": page_count,
            "truncated": bool(next_page_token),
            "next_page_token": next_page_token,
        }

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._settings.google_health_api_base_url.rstrip('/')}{path}"
        try:
            response = await self._http.get(
                url,
                params=params,
                headers={
                    "Authorization": f"Bearer {self._access_token}",
                    "Accept": "application/json",
                },
            )
        except httpx.TimeoutException as exc:
            raise GoogleHealthAPIError(
                "Google Health API request timed out. Please retry."
            ) from exc
        except httpx.HTTPError as exc:
            raise GoogleHealthAPIError(
                "Could not reach Google Health API. Please retry."
            ) from exc

        if response.status_code == 401:
            raise GoogleHealthAPIError(
                "Google authorization expired or was revoked. Reconnect your Google account."
            )
        if response.status_code == 403:
            raise GoogleHealthAPIError(
                "Google denied access. Check that the Google Health API is enabled "
                "and the required read-only data scopes were granted."
            )
        if response.status_code == 404:
            raise GoogleHealthAPIError(
                "The requested Google Health resource or metric is unavailable "
                "for this account."
            )
        if response.is_error:
            # Do not forward raw response bodies: Google errors can contain
            # request metadata. Keep user-facing errors concise.
            raise GoogleHealthAPIError(
                f"Google Health API returned HTTP {response.status_code}."
            )

        try:
            return response.json()
        except ValueError as exc:
            raise GoogleHealthAPIError(
                "Google Health API returned an invalid JSON response."
            ) from exc
