# Google Health API data coverage

This connector uses the Google Health API v4 data-point list endpoint. The metric IDs and scope mapping below are based on Google's published data-type catalogue.

| Connector metric | Google Health data type | OAuth scope | Record style |
|---|---|---|---|
| steps | steps | activity_and_fitness.readonly | interval |
| distance | distance | activity_and_fitness.readonly | interval |
| active-energy-burned | active-energy-burned | activity_and_fitness.readonly | interval |
| exercise | exercise | activity_and_fitness.readonly | session |
| heart-rate | heart-rate | health_metrics_and_measurements.readonly | sample |
| heart-rate-variability | heart-rate-variability | health_metrics_and_measurements.readonly | sample |
| daily-heart-rate-variability | daily-heart-rate-variability | health_metrics_and_measurements.readonly | daily |
| daily-resting-heart-rate | daily-resting-heart-rate | health_metrics_and_measurements.readonly | daily |
| oxygen-saturation | oxygen-saturation | health_metrics_and_measurements.readonly | sample |
| daily-respiratory-rate | daily-respiratory-rate | health_metrics_and_measurements.readonly | daily |
| weight | weight | health_metrics_and_measurements.readonly | sample |
| sleep | sleep | sleep.readonly | session |

The full scope URI prefix is https://www.googleapis.com/auth/googlehealth.

## Source-family selection

For supported types, use:

users/me/dataSourceFamilies/google-sources

Google documents this family as including Google first-party sources, manually logged data, and Health Connect data. It excludes manually logged data only from the google-wearables family, not google-sources.

For sleep, omit the dataSourceFamily parameter because the API does not support source-family filtering for sleep. Do not assume that sleep data is NoiseFit data merely because it appears in the Google account; inspect the source metadata returned in the record and validate the source attribution.

## Known limits

- The Google Health API is a cloud API, not a REST facade over the phone's Health Connect database.
- A partner app must share data with Google Health for it to become queryable.
- Third-party records may not be available for every metric.
- Manufacturer-specific scores such as proprietary recovery, effort, readiness, stress, or stamina may not have a corresponding Google Health data type.
- A missing data point is not equivalent to a zero measurement.
- Data freshness depends on when the manufacturer app last synced to Google Health.
- The API's sleep and exercise list endpoints have a maximum page size of 25.
- List endpoints paginate through nextPageToken. The connector bounds page count and reports when a result is truncated.
- Raw heart-rate and HRV samples can be high volume. Prefer daily summaries for long-period trend analysis where the API offers them.

## First live validation checklist

1. Authorize the intended Google account with the read-only scopes.
2. Query steps for the last 7 days.
3. Query sleep for the last 7 days.
4. Query heart-rate, HRV, resting heart-rate, distance, and weight.
5. Inspect the source metadata of each returned record.
6. Verify at least one record identifies the NoiseFit/Noise REP source (or the partner/source identity used by Google's API).
7. Record metrics that are absent, unavailable, or not shared by NoiseFit.
