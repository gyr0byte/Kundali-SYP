"""Pure Panchang classifications from supplied angles and a Gregorian date."""

from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from math import isfinite
from typing import Final, Literal

from app.calc.nakshatra_names import NAKSHATRA_NAMES

Angle = int | float | Fraction
Paksha = Literal["shukla", "krishna"]

_TITHI_NAMES: Final = (
    "pratipada",
    "dvitiya",
    "tritiya",
    "chaturthi",
    "panchami",
    "shashthi",
    "saptami",
    "ashtami",
    "navami",
    "dashami",
    "ekadashi",
    "dvadashi",
    "trayodashi",
    "chaturdashi",
)
_NITYA_YOGA_NAMES: Final = (
    "vishkambha",
    "priti",
    "ayushman",
    "saubhagya",
    "shobhana",
    "atiganda",
    "sukarma",
    "dhriti",
    "shula",
    "ganda",
    "vriddhi",
    "dhruva",
    "vyaghata",
    "harshana",
    "vajra",
    "siddhi",
    "vyatipata",
    "variyan",
    "parigha",
    "shiva",
    "siddha",
    "sadhya",
    "shubha",
    "shukla",
    "brahma",
    "indra",
    "vaidhriti",
)
_MOVABLE_KARANAS: Final = ("bava", "balava", "kaulava", "taitila", "gara", "vanija", "vishti")
_KARANA_NAMES: Final = ("kimstughna",) + _MOVABLE_KARANAS * 8 + ("shakuni", "chatushpada", "naga")


@dataclass(frozen=True)
class IndexedLimb:
    index: int
    id: str


@dataclass(frozen=True)
class Tithi:
    index: int
    id: str
    paksha: Paksha
    ordinal: int


def _degrees(angle: Angle) -> Fraction:
    """Preserve the represented number, including the exact binary value of floats."""
    if isinstance(angle, bool) or not isinstance(angle, (int, float, Fraction)):
        raise ValueError("Angle must be an integer, a finite float, or a Fraction")
    if isinstance(angle, float) and not isfinite(angle):
        raise ValueError("Angle must be finite")
    return Fraction(angle)


def _elongation(solar_longitude: Angle, lunar_longitude: Angle) -> Fraction:
    return (_degrees(lunar_longitude) - _degrees(solar_longitude)) % 360


def tithi(solar_longitude: Angle, lunar_longitude: Angle) -> Tithi:
    index = _elongation(solar_longitude, lunar_longitude) // 12
    paksha: Paksha = "shukla" if index < 15 else "krishna"
    ordinal = index % 15 + 1
    if ordinal == 15:
        name = "purnima" if paksha == "shukla" else "amavasya"
    else:
        name = _TITHI_NAMES[ordinal - 1]
    return Tithi(index=index, id=name, paksha=paksha, ordinal=ordinal)


def nakshatra(lunar_longitude: Angle) -> IndexedLimb:
    index = 3 * (_degrees(lunar_longitude) % 360) // 40
    return IndexedLimb(index=index, id=NAKSHATRA_NAMES[index].lower().replace(" ", "_"))


def nitya_yoga(solar_longitude: Angle, lunar_longitude: Angle) -> IndexedLimb:
    """Classify the angular sum as calendar Yoga."""
    total = (_degrees(lunar_longitude) + _degrees(solar_longitude)) % 360
    index = 3 * total // 40
    return IndexedLimb(index=index, id=_NITYA_YOGA_NAMES[index])


def karana(solar_longitude: Angle, lunar_longitude: Angle) -> IndexedLimb:
    index = _elongation(solar_longitude, lunar_longitude) // 6
    return IndexedLimb(index=index, id=_KARANA_NAMES[index])


def civil_vara(day: date) -> int:
    """Return the Gregorian civil weekday as an ISO index (Monday = 1)."""
    if not isinstance(day, date) or isinstance(day, datetime):
        raise ValueError("Civil Vara requires a Gregorian date")
    return day.isoweekday()
