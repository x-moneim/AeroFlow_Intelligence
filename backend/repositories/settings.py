from psycopg import Connection
from psycopg.rows import DictRow


def weather_enforcement(connection: Connection[DictRow]) -> DictRow | None:
    return connection.execute("SELECT enabled FROM operational.weather_enforcement").fetchone()


def set_weather_enforcement(connection: Connection[DictRow], enabled: bool) -> DictRow | None:
    return connection.execute("""
        UPDATE operational.weather_enforcement SET enabled = %s RETURNING enabled
    """, (enabled,)).fetchone()
