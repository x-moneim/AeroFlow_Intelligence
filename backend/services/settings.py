from database import read_transaction, write_transaction
from errors import DataUnavailable
from models import WeatherEnforcementSetting
from repositories import settings as repository


def weather_enforcement() -> WeatherEnforcementSetting:
    with read_transaction() as connection:
        row = repository.weather_enforcement(connection)
        if row is None:
            raise DataUnavailable("Weather enforcement setting unavailable")
        return WeatherEnforcementSetting.model_validate(row)


def set_weather_enforcement(setting: WeatherEnforcementSetting) -> WeatherEnforcementSetting:
    with write_transaction() as connection:
        row = repository.set_weather_enforcement(connection, setting.enabled)
        if row is None:
            raise DataUnavailable("Weather enforcement setting unavailable")
        return WeatherEnforcementSetting.model_validate(row)
