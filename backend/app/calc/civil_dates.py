"""Map Gregorian dates to UTC using the project's pinned IANA rules."""

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfoNotFoundError

from app.calc.timezones import load_timezone

MIN_DATE = date(1801, 1, 1)
MAX_DATE = date(2199, 12, 31)
_DAY = 86_400
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

CivilDateErrorCode = Literal[
    "invalid_date", "civil_date_out_of_range", "invalid_timezone", "nonexistent_local_date"
]


class CivilDateError(ValueError):
    def __init__(self, message: str, *, code: CivilDateErrorCode) -> None:
        super().__init__(message)
        self.code = code


def civil_date_spans(day: date, timezone: str) -> tuple[tuple[int, int], ...]:
    """Return the complete UTC preimage as half-open spans of POSIX seconds."""
    if not isinstance(day, date) or isinstance(day, datetime):
        raise CivilDateError("Civil-date spans require a Gregorian date", code="invalid_date")
    if not MIN_DATE <= day <= MAX_DATE:
        raise CivilDateError(
            "Date outside the supported civil-date range", code="civil_date_out_of_range"
        )
    if not isinstance(timezone, str):
        raise CivilDateError("Invalid IANA timezone identifier", code="invalid_timezone")
    try:
        zone = load_timezone(timezone)
    except ZoneInfoNotFoundError:
        raise CivilDateError("Invalid IANA timezone identifier", code="invalid_timezone") from None

    midnight = (day - _EPOCH.date()).days * _DAY
    spans: list[tuple[int, int]] = []
    start: int | None = None
    # UTC offsets are strictly within 24 hours. All matches fit in this
    # three-day window, and its last second cannot map to the selected date.
    for second in range(midnight - _DAY, midnight + 2 * _DAY):
        if (_EPOCH + timedelta(seconds=second)).astimezone(zone).date() == day:
            if start is None:
                start = second
        elif start is not None:
            spans.append((start, second))
            start = None
    if not spans:
        raise CivilDateError(
            "This local date did not occur in the profile timezone", code="nonexistent_local_date"
        )
    return tuple(spans)
