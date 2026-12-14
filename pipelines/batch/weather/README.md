# Weather batch

This is a one-shot batch job. It reads airport coordinates from
`operational.airport`, requests current conditions and hourly history from the
Open-Meteo Forecast API and archives each response body verbatim before
decoding it. It then validates observations against `WeatherObservation` in
`contracts/data/entities.schema.json` and transactionally upserts accepted rows
into `staging.weather` and `curated.weather_observations`. The quarantine file
records reasons and links rejected responses or observations to their archive.

The existing `mart.v_weather_history` and `mart.v_weather_current` are regular
views over curated observations, so they reflect each successful load without
a refresh operation. Missing or stale current data remains `UNKNOWN` according
to the existing view and backend contract. Repeated airport/timestamp rows are
upserted and counted in `monitoring.pipeline_runs.duplicate_count`.

The batch uses `WEATHER_MAX_AGE_MINUTES` (default 60), shared with the API.
An airport whose latest eligible observation is stale has its records
quarantined. Fresh airports also retain valid hourly history from the same
response and use a valid current observation in preference to a same-hour row.
An attempt with no fresh airport fails after archiving and recording its
rejections. Earlier database observations remain available.

Open-Meteo data are attributed as “Weather data: Open-Meteo.com, CC BY 4.0”.
The free API terms limit use to non-commercial projects; the provider describes
educational use as eligible. Review the current [API documentation](https://open-meteo.com/en/docs),
[terms](https://open-meteo.com/en/terms), and [CC BY 4.0 licence](https://open-meteo.com/en/license)
before redistributing the data.

## Run once

```bash
docker compose --profile batch run --build --rm weather-batch
```

The `weather_ingestion` Airflow DAG runs every 30 minutes. It caps eligible
observations and evaluates freshness at the data interval end or fetch time,
whichever comes first. A cleared task retains its original interval. Each
attempt makes a new request to the rolling Open-Meteo Forecast API, so old
intervals can fail when the relevant provider history is no longer available.
One-shot runs evaluate freshness at fetch time.

For a manual same-interval retry, set `BATCH_INTERVAL_START` and
`BATCH_INTERVAL_END` to the original timezone-aware ISO 8601 bounds and pass
them to the job. Use both bounds from the same attempt.

```bash
docker compose --profile batch run --rm \
  -e BATCH_INTERVAL_START="$BATCH_INTERVAL_START" \
  -e BATCH_INTERVAL_END="$BATCH_INTERVAL_END" weather-batch
```

## Outputs and checks

- Raw API response bodies: `storage/raw/weather/open-meteo-<run-id>-<airport-id>.json`
- Rejected observations and response errors: `storage/quarantine/weather/weather-<run-id>.json`
- Durable rows: `staging.weather`, `curated.weather_observations`
- Run status, counts and timestamps: `monitoring.pipeline_runs`
- Published weather views: `mart.v_weather_current`, `mart.v_weather_history`

Unit checks run with

```bash
python -m unittest discover -s tests -p test_weather_batch.py
```

See the [demonstration procedure](../../../docs/demo.md) for checking published
observations through FastAPI and Weather Intelligence.
