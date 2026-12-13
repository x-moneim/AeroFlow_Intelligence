# Weather batch

This is a one-shot batch job. It reads airport coordinates from
`operational.airport`, requests current conditions and hourly history from the
Open-Meteo Forecast API, validates normalized observations against
`WeatherObservation` in `contracts/data/entities.schema.json`, archives source
responses, quarantines rejected rows, and transactionally upserts accepted
observations into `staging.weather` and `curated.weather_observations`.

The existing `mart.v_weather_history` and `mart.v_weather_current` are regular
views over curated observations, so they reflect each successful load without
a refresh operation. Missing or stale current data remains `UNKNOWN` according
to the existing view and backend contract. Repeated airport/timestamp rows are
upserted and counted in `monitoring.pipeline_runs.duplicate_count`.

Open-Meteo data are attributed as “Weather data: Open-Meteo.com, CC BY 4.0”.
The free API terms limit use to non-commercial projects; the provider describes
educational use as eligible. Review the current [API documentation](https://open-meteo.com/en/docs),
[terms](https://open-meteo.com/en/terms), and [CC BY 4.0 licence](https://open-meteo.com/en/license)
before redistributing the data.

## Run once

```powershell
docker compose --profile batch run --build --rm weather-batch
```

The job is deliberately one-shot. On Windows, install the Task Scheduler task
from an ordinary PowerShell session in the repository:

```powershell
.\pipelines\batch\weather\install-task.ps1
Start-ScheduledTask -TaskName AeroFlow-WeatherBatch
```

The task runs at 00:10 and repeats every 30 minutes while the installing user
is logged in. Docker Desktop must be running. Each invocation runs the weather
job followed by the analytics facts quality-gated rebuild; output is appended
to `storage/logs/scheduled-dataops-batch.log`. To remove the task, run
`Unregister-ScheduledTask -TaskName AeroFlow-WeatherBatch -Confirm:$false`.
Set `WEATHER_MAX_AGE_MINUTES` to change the freshness gate (default: 60).
Airflow is not used for this schedule.

## Outputs and checks

- Raw API responses: `storage/raw/weather/`
- Invalid normalized observations: `storage/quarantine/weather/`
- Durable rows: `staging.weather`, `curated.weather_observations`
- Run status, counts and timestamps: `monitoring.pipeline_runs`
- Queryable BI/API observations: `mart.v_weather_current`, `mart.v_weather_history`

Unit checks run with:

```powershell
python -m unittest discover -s tests -p test_weather_batch.py
```

## Screenshot placeholders

![Weather batch successful run](../../../docs/screenshots/weather-batch-success.png)

![Weather BI current observation](../../../docs/screenshots/weather-current-bi.png)
