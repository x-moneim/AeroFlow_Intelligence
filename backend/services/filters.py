from datetime import date, datetime

from errors import ApiError


def validate_range(start: date | datetime | None, end: date | datetime | None) -> None:
    if start is not None and end is not None and start > end:
        raise ApiError(400, "Range start must be on or before range end")
