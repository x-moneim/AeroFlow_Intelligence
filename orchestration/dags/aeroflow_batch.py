"""Schedule the existing batch entry points with Airflow data intervals."""

from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, CronDataIntervalTimetable


DAG_OPTIONS = {
    "start_date": pendulum.datetime(2026, 1, 1, tz="UTC"),
    "catchup": False,
    "is_paused_upon_creation": False,
    "max_active_runs": 1,
    "max_active_tasks": 1,
    "tags": ["aeroflow", "batch"],
}

TASK_OPTIONS = {
    "env": {
        "BATCH_INTERVAL_START": "{{ (dag_run.data_interval_start or dag_run.run_after).isoformat() }}",
        "BATCH_INTERVAL_END": "{{ (dag_run.data_interval_end or dag_run.run_after).isoformat() }}",
    },
    "append_env": True,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "execution_timeout": timedelta(minutes=10),
    "do_xcom_push": False,
}


with DAG(
    dag_id="weather_ingestion",
    schedule=CronDataIntervalTimetable("*/30 * * * *", timezone="UTC"),
    **DAG_OPTIONS,
):
    BashOperator(
        task_id="ingest_weather",
        bash_command="exec python3 /opt/aeroflow/weather/run.py",
        **TASK_OPTIONS,
    )

with DAG(
    dag_id="analytics_refresh",
    schedule=CronDataIntervalTimetable("5,35 * * * *", timezone="UTC"),
    **DAG_OPTIONS,
):
    BashOperator(
        task_id="publish_statistics",
        bash_command=(
            'exec python3 /opt/aeroflow/analytics/run.py '
            '--interval-start "$BATCH_INTERVAL_START" --interval-end "$BATCH_INTERVAL_END"'
        ),
        **TASK_OPTIONS,
    )
