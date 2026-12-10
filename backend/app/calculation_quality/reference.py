"""Internal raw Swiss reference calls used only by the offline evaluator."""

from ctypes import byref, c_double, create_string_buffer
from typing import cast

from swisseph_ffi import (  # type: ignore[import-untyped]
    SE_JUPITER,
    SE_MARS,
    SE_MEAN_NODE,
    SE_MERCURY,
    SE_MOON,
    SE_SATURN,
    SE_SIDM_KRISHNAMURTI,
    SE_SIDM_LAHIRI,
    SE_SIDM_LAHIRI_1940,
    SE_SIDM_RAMAN,
    SE_SUN,
    SE_TRUE_NODE,
    SE_VENUS,
    SEFLG_MOSEPH,
    SEFLG_NONUT,
    SEFLG_SIDEREAL,
    SEFLG_SPEED,
    SEFLG_SWIEPH,
)

from app.calc.ayanamsha import SWE_LOCK, AyanamshaMode, CalculationError, get_swe_engine
from app.calculation_quality.models import Source

PLANETS = {
    "sun": SE_SUN,
    "moon": SE_MOON,
    "mercury": SE_MERCURY,
    "venus": SE_VENUS,
    "mars": SE_MARS,
    "jupiter": SE_JUPITER,
    "saturn": SE_SATURN,
}
_MODES = {
    AyanamshaMode.LAHIRI: SE_SIDM_LAHIRI,
    AyanamshaMode.LAHIRI_1940: SE_SIDM_LAHIRI_1940,
    AyanamshaMode.RAMAN: SE_SIDM_RAMAN,
    AyanamshaMode.KRISHNAMURTI: SE_SIDM_KRISHNAMURTI,
}


def _source(flags: int) -> Source:
    source = flags & 7  # JPL=1, Swiss=2, Moshier=4.
    if flags < 0 or source not in {SEFLG_SWIEPH, SEFLG_MOSEPH}:
        raise CalculationError("Reference engine did not provide supported data")
    return "swieph" if source == SEFLG_SWIEPH else "moshier"


def position(
    jd: float, body: str, mode: AyanamshaMode | None, node: str = "mean"
) -> tuple[float, float, Source]:
    body_id = (
        (SE_TRUE_NODE if node == "true" else SE_MEAN_NODE)
        if body in {"rahu", "ketu"}
        else PLANETS[body]
    )
    output = (c_double * 6)()
    flags = SEFLG_SWIEPH | SEFLG_SPEED
    with SWE_LOCK:
        engine = get_swe_engine()
        if mode is not None:
            engine.swe_set_sid_mode(_MODES[mode], 0, 0)
            flags |= SEFLG_SIDEREAL
        returned = int(
            engine.swe_calc_ut(c_double(jd), body_id, flags, output, create_string_buffer(256))
        )
    longitude = (float(output[0]) + (180 if body == "ketu" else 0)) % 360
    return longitude, float(output[3]), _source(returned)


def ascendant(jd: float, lat: float, lon: float, mode: AyanamshaMode) -> float:
    cusps, angles = (c_double * 13)(), (c_double * 10)()
    with SWE_LOCK:
        engine = get_swe_engine()
        engine.swe_set_sid_mode(_MODES[mode], 0, 0)
        status = engine.swe_houses_ex(jd, SEFLG_SIDEREAL, lat, lon, ord("W"), cusps, angles)
    if status < 0:
        raise CalculationError("Reference house calculation was unavailable")
    return float(angles[0]) % 360


def ayanamsha(jd: float, mode: AyanamshaMode) -> tuple[float, Source]:
    out = c_double()
    with SWE_LOCK:
        engine = get_swe_engine()
        engine.swe_set_sid_mode(_MODES[mode], 0, 0)
        received = engine.swe_get_ayanamsa_ex_ut(
            jd, SEFLG_SWIEPH | SEFLG_NONUT, byref(out), create_string_buffer(256)
        )
    return out.value, _source(cast(int, received))
