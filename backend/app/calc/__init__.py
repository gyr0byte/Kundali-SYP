"""Deterministic calculation engine. Must NEVER import from app.ai."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.calc.ayanamsha import AyanamshaMode as AyanamshaMode
    from app.calc.ayanamsha import CalculationError as CalculationError
    from app.calc.ayanamsha import get_ayanamsha_degrees as get_ayanamsha_degrees
    from app.calc.ephemeris import EphemerisSource as EphemerisSource
    from app.calc.ephemeris import NodeType as NodeType
    from app.calc.ephemeris import calculate_positions as calculate_positions
    from app.calc.facts import CALCULATION_PRESETS as CALCULATION_PRESETS
    from app.calc.facts import ENGINE_VERSION as ENGINE_VERSION
    from app.calc.facts import SUPPORTED_YEAR_DAYS as SUPPORTED_YEAR_DAYS
    from app.calc.facts import ChartFactLagna as ChartFactLagna
    from app.calc.facts import ChartFactPlacement as ChartFactPlacement
    from app.calc.facts import ChartFacts as ChartFacts
    from app.calc.facts import ChartMetadata as ChartMetadata
    from app.calc.facts import ChartSettings as ChartSettings
    from app.calc.facts import compute_chart_facts as compute_chart_facts
    from app.calc.houses import compute_lagna as compute_lagna
    from app.calc.houses import degree_in_sign as degree_in_sign
    from app.calc.houses import house_of as house_of
    from app.calc.houses import is_lagna_boundary_sensitive as is_lagna_boundary_sensitive
    from app.calc.houses import normalize_longitude as normalize_longitude
    from app.calc.houses import quantize_longitude as quantize_longitude
    from app.calc.houses import sign_name as sign_name
    from app.calc.houses import sign_of as sign_of
    from app.calc.nakshatra import nakshatra_of as nakshatra_of
    from app.calc.timeconv import TimeConversionError as TimeConversionError
    from app.calc.timeconv import TimeConversionResult as TimeConversionResult
    from app.calc.timeconv import TimeInput as TimeInput
    from app.calc.timeconv import convert_local_to_utc_jd as convert_local_to_utc_jd

# Resolve existing package exports on access so pure submodules can be
# imported in isolation from the Swiss Ephemeris-backed modules.
_EXPORT_MODULES = {
    "AyanamshaMode": "ayanamsha",
    "CALCULATION_PRESETS": "facts",
    "CalculationError": "ayanamsha",
    "ChartFactLagna": "facts",
    "ChartFactPlacement": "facts",
    "ChartFacts": "facts",
    "ChartMetadata": "facts",
    "ChartSettings": "facts",
    "ENGINE_VERSION": "facts",
    "EphemerisSource": "ephemeris",
    "NodeType": "ephemeris",
    "SUPPORTED_YEAR_DAYS": "facts",
    "TimeConversionError": "timeconv",
    "TimeConversionResult": "timeconv",
    "TimeInput": "timeconv",
    "calculate_positions": "ephemeris",
    "compute_chart_facts": "facts",
    "compute_lagna": "houses",
    "convert_local_to_utc_jd": "timeconv",
    "degree_in_sign": "houses",
    "get_ayanamsha_degrees": "ayanamsha",
    "house_of": "houses",
    "is_lagna_boundary_sensitive": "houses",
    "nakshatra_of": "nakshatra",
    "normalize_longitude": "houses",
    "quantize_longitude": "houses",
    "sign_name": "houses",
    "sign_of": "houses",
}
__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str) -> Any:
    module = _EXPORT_MODULES.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{module}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(globals().keys() | _EXPORT_MODULES.keys())
