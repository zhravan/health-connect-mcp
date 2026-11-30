from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ACTIVITY_SCOPE = (
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
)
VITALS_SCOPE = (
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly"
)
SLEEP_SCOPE = "https://www.googleapis.com/auth/googlehealth.sleep.readonly"
NUTRITION_SCOPE = "https://www.googleapis.com/auth/googlehealth.nutrition.readonly"

METRIC_SCOPES = {
    "steps": ACTIVITY_SCOPE,
    "distance": ACTIVITY_SCOPE,
    "active-energy-burned": ACTIVITY_SCOPE,
    "exercise": ACTIVITY_SCOPE,
    "heart-rate": VITALS_SCOPE,
    "daily-resting-heart-rate": VITALS_SCOPE,
    "daily-heart-rate-variability": VITALS_SCOPE,
    "oxygen-saturation": VITALS_SCOPE,
    "daily-respiratory-rate": VITALS_SCOPE,
    "weight": VITALS_SCOPE,
    "sleep": SLEEP_SCOPE,
    "nutrition-log": NUTRITION_SCOPE,
}

# Google Health API data-point filter field names. These are the API's JSON
# field names, not Health Connect Android SDK record names.
METRIC_FILTER_FIELDS = {
    "steps": "steps.interval.start_time",
    "distance": "distance.interval.start_time",
    "active-energy-burned": "activeEnergyBurned.interval.start_time",
    "exercise": "exercise.interval.civil_start_time",
    "heart-rate": "heartRate.sample_time.physical_time",
    "daily-resting-heart-rate": "dailyRestingHeartRate.date",
    "daily-heart-rate-variability": "dailyHeartRateVariability.date",
    "oxygen-saturation": "oxygenSaturation.sample_time.physical_time",
    "daily-respiratory-rate": "dailyRespiratoryRate.date",
    "weight": "weight.sample_time.physical_time",
    "sleep": "sleep.interval.end_time",
    "nutrition-log": "nutritionLog.interval.start_time",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    google_health_api_base_url: str = "https://health.googleapis.com/v4"
    google_health_data_source_family: str = (
        "users/me/dataSourceFamilies/google-sources"
    )
    google_health_request_timeout_seconds: float = Field(default=20, gt=0, le=120)
    google_health_page_size: int = Field(default=1000, ge=1, le=10000)
    google_health_max_pages: int = Field(default=5, ge=1, le=20)

    # Local API-client development only. Production requests must obtain the
    # upstream Google token from the authenticated MCP OAuth session.
    google_health_dev_access_token: str | None = None

    public_base_url: str = "http://localhost:8000"
    google_client_id: str | None = None
    google_client_secret: str | None = None

    @property
    def google_health_scopes(self) -> list[str]:
        return [
            ACTIVITY_SCOPE,
            VITALS_SCOPE,
            SLEEP_SCOPE,
            NUTRITION_SCOPE,
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
