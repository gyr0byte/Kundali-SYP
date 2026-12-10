"""Execute bounded fixture operations against the existing calculation engine."""

from collections.abc import Iterator
from ctypes import c_double, create_string_buffer
from datetime import UTC, date, datetime, time, timedelta
from fractions import Fraction

from swisseph_ffi import SE_MOON, SEFLG_SPEED, SEFLG_SWIEPH  # type: ignore[import-untyped]

from app.calc.ayanamsha import (
    SWE_LOCK,
    AyanamshaMode,
    CalculationError,
    get_ayanamsha_degrees,
    get_swe_engine,
)
from app.calc.bikram_sambat import (
    BikramSambatDate,
    CalendarDateError,
    ad_to_bs,
    bs_to_ad,
    parse_ad_date,
)
from app.calc.dasha import DashaPeriod, calculate_vimshottari, calculate_vimshottari_from_chart
from app.calc.dignity import classify_dignity
from app.calc.divisional import Division, divide_stored_longitude, divisional_sign
from app.calc.ephemeris import (
    CelestialBody,
    EphemerisDateRangeError,
    _calc_single_body,
    calculate_positions,
)
from app.calc.facts import (
    ChartFactLagna,
    ChartFactPlacement,
    ChartFacts,
    ChartFactSensitivity,
    ChartSettings,
    compute_chart_facts,
)
from app.calc.houses import house_of, normalize_longitude
from app.calc.moon_window import calculate_moon_window
from app.calc.nakshatra import nakshatra_of
from app.calc.nakshatra_names import NAKSHATRA_NAMES
from app.calc.timeconv import (
    TimeConversionError,
    TimeInput,
    convert_local_to_utc_jd,
    utc_to_julian_day,
)
from app.calc.transits import find_ingresses
from app.calculation_quality import reference
from app.calculation_quality.models import (
    ChartFixture,
    Detail,
    Manifest,
    Module,
    Observation,
    Probe,
    Source,
    Status,
    Unit,
    Value,
    numeric_error,
)


class Evaluation:
    def __init__(self, manifest: Manifest) -> None:
        self.manifest = manifest
        self.references = {ref.id: ref.category for ref in manifest.references}
        self.rows: list[Observation] = []

    def record(
        self,
        case: str,
        module: Module,
        metric: str,
        ref: str,
        convention: str,
        *,
        actual: Value | None = None,
        expected: Value | None = None,
        unit: Unit = "category",
        tolerance: float | None = None,
        source: Source | None = None,
        state: Status | None = None,
        reason: Detail | None = None,
    ) -> None:
        error = None
        if state is None:
            if actual is None or expected is None:
                raise ValueError("Missing observed or reference value")
            if tolerance is None:
                agrees = actual == expected
            else:
                error = numeric_error(actual, expected, unit)
                agrees = error <= tolerance
            state = "passed" if agrees else "failed"
            reason = (
                "within_tolerance"
                if agrees
                else ("classification_mismatch" if tolerance is None else "exceeded_tolerance")
            )
        if reason is None:
            raise ValueError("Missing observation reason")
        self.rows.append(
            Observation(
                case_id=case,
                module=module,
                metric=metric,
                reference=ref,
                evidence=self.references[ref],
                convention=convention,
                actual=actual,
                expected=expected,
                unit=unit,
                tolerance=tolerance,
                error=error,
                status=state,
                detail=reason,
                source=source,
            )
        )

    def run(self) -> tuple[Observation, ...]:
        charts = {}
        for fixture in self.manifest.charts:
            try:
                charts[fixture.id] = self.chart(fixture)
            except (TimeConversionError, CalculationError):
                self.record(
                    fixture.id,
                    "ephemeris",
                    "chart_execution",
                    "direct-swiss",
                    chart_convention(fixture),
                    actual="unavailable",
                    expected="available",
                    state="not_run",
                    reason="engine_error",
                )
        if "utc-j2000" in charts and "same-instant-nepal" in charts:
            self.record(
                "same-instant-nepal",
                "civil",
                "equivalent_local_instant",
                "repeated-input",
                "Same UTC epoch, coordinates and settings using two IANA zones",
                actual=_yes(_same_chart(charts["utc-j2000"], charts["same-instant-nepal"])),
                expected="yes",
            )
        for probe in self.manifest.probes:
            try:
                self.probe(probe)
            except CalculationError:
                self.record(
                    probe.id,
                    probe.module,
                    probe.operation,
                    probe.reference,
                    "Configured fixture",
                    state="not_run",
                    reason="engine_error",
                )
        return tuple(
            sorted(
                self.rows,
                key=lambda row: (
                    row.module,
                    row.evidence,
                    row.metric,
                    row.case_id,
                    row.reference,
                ),
            )
        )

    def chart(self, fixture: ChartFixture) -> ChartFacts:
        inputs = TimeInput(**fixture.input.model_dump())
        convention = chart_convention(fixture)
        settings = ChartSettings(
            ayanamsha=fixture.ayanamsha, node_type=fixture.node, year_days=fixture.year_days
        )
        chart = compute_chart_facts(inputs, settings)
        context = chart.metadata
        jd, body_source = context.julian_day, context.ephemeris_source
        tol = self.manifest.tolerances
        lagna = next(fact for fact in chart.facts if isinstance(fact, ChartFactLagna))
        planets = {
            fact.id[2:]: fact for fact in chart.facts if isinstance(fact, ChartFactPlacement)
        }
        raw_lagna = reference.ascendant(jd, inputs.latitude, inputs.longitude, fixture.ayanamsha)
        aya, source = reference.ayanamsha(jd, fixture.ayanamsha)

        def row(
            module: Module,
            metric: str,
            ref: str,
            actual: Value,
            expected: Value,
            *,
            unit: Unit = "category",
            tolerance: float | None = None,
            source: Source | None = None,
            boundary: bool = False,
        ) -> None:
            self.record(
                fixture.id,
                module,
                metric,
                ref,
                convention,
                actual=actual,
                expected=expected,
                unit=unit,
                tolerance=tolerance,
                source=source,
                state="inconclusive" if boundary else None,
                reason="boundary_overlap" if boundary else None,
            )

        row(
            "ephemeris",
            "ayanamsha",
            "direct-swiss",
            get_ayanamsha_degrees(jd, fixture.ayanamsha),
            aya,
            unit="degrees",
            tolerance=tol.longitude_degrees,
            source=source,
        )
        row(
            "houses",
            "lagna_longitude",
            "direct-swiss",
            lagna.longitude,
            raw_lagna,
            unit="degrees",
            tolerance=tol.longitude_degrees,
        )
        edge = min(raw_lagna % 30, 30 - raw_lagna % 30)
        row(
            "houses",
            "lagna_sign",
            "direct-swiss",
            str(lagna.sign_index),
            str(int(raw_lagna // 30)),
            boundary=edge <= tol.lagna_uncertainty_degrees,
        )
        row(
            "houses",
            "lagna_sensitivity",
            "whole-sign",
            _yes(any(isinstance(fact, ChartFactSensitivity) for fact in chart.facts)),
            _yes(
                min(lagna.longitude % 30, 30 - lagna.longitude % 30) < tol.lagna_uncertainty_degrees
            ),
        )

        for body, planet in planets.items():
            native_lon, native_speed, native_source = reference.position(
                jd, body, fixture.ayanamsha, fixture.node
            )
            row(
                "ephemeris",
                f"{body}_longitude",
                "direct-swiss",
                planet.longitude,
                native_lon,
                unit="degrees",
                tolerance=tol.longitude_degrees,
                source=native_source,
            )
            row(
                "ephemeris",
                f"{body}_speed",
                "direct-swiss",
                planet.speed,
                native_speed,
                unit="degrees_per_day",
                tolerance=tol.speed_degrees_per_day,
                source=native_source,
            )
            retrograde = body in {"rahu", "ketu"} or (
                body not in {"sun", "moon"} and native_speed < 0
            )
            row(
                "ephemeris",
                f"{body}_retrograde",
                "direct-swiss",
                _yes(planet.retrograde),
                _yes(retrograde),
                boundary=body not in {"rahu", "ketu"}
                and abs(native_speed) < tol.speed_degrees_per_day,
            )
            lagna_sign, body_sign = int(lagna.longitude // 30), int(planet.longitude // 30)
            row(
                "houses",
                f"{body}_whole_sign_house",
                "whole-sign",
                str(planet.house),
                str((body_sign - lagna_sign + 12) % 12 + 1),
            )
            if body == "moon":
                # At six decimals, allow both sides of an edge in the encoding interval.
                possible = {
                    _pada_index(native_lon - 0.000000500001),
                    _pada_index(native_lon + 0.000000500001),
                }
                nakshatra, pada = divmod(_pada_index(native_lon), 4)
                row(
                    "lunar",
                    "moon_nakshatra_pada",
                    "direct-swiss",
                    f"{planet.nakshatra}/{planet.pada}",
                    f"{NAKSHATRA_NAMES[nakshatra]}/{pada + 1}",
                    boundary=len(possible) != 1,
                )
                # This isolates the binning from the ephemeris comparison.
                nakshatra, pada = divmod(_pada_index(planet.longitude), 4)
                row(
                    "lunar",
                    "stored_moon_bin",
                    "nakshatra",
                    f"{planet.nakshatra}/{planet.pada}",
                    f"{NAKSHATRA_NAMES[nakshatra]}/{pada + 1}",
                )

        separation = (planets["ketu"].longitude - planets["rahu"].longitude) % 360
        row(
            "ephemeris",
            "node_opposition",
            "whole-sign",
            separation,
            180.0,
            unit="degrees",
            tolerance=0.0000011,
        )
        row(
            "ephemeris",
            "operating_source",
            "direct-swiss",
            body_source,
            _combined_source(jd, fixture),
            source=body_source,
        )

        alternate = (
            AyanamshaMode.RAMAN
            if fixture.ayanamsha != AyanamshaMode.RAMAN
            else AyanamshaMode.LAHIRI
        )
        compute_chart_facts(inputs, ChartSettings(ayanamsha=alternate, node_type=fixture.node))
        repeated = compute_chart_facts(inputs, settings)
        row(
            "ephemeris",
            "repeat_after_mode_change",
            "repeated-input",
            _yes(repeated == chart),
            "yes",
        )
        row(
            "ephemeris",
            "external_label_does_not_change_facts",
            "repeated-input",
            _yes(
                compute_chart_facts(inputs, settings, chart_id="synthetic-label").facts
                == chart.facts
            ),
            "yes",
        )

        dasha = calculate_vimshottari_from_chart(chart, time_certainty=fixture.certainty)
        certainty = "conditional" if dasha.is_conditional else "established"
        row(
            "uncertainty",
            "dasha_time_certainty",
            "vimshottari",
            certainty,
            "conditional" if fixture.certainty == "approximate" else "established",
        )
        if fixture.baseline:
            baseline = fixture.baseline
            moon = planets["moon"]
            original = f"Public golden chart SHA-256 {baseline.fixture_sha256}"
            comparisons: tuple[tuple[Module, str, float, float], ...] = (
                ("ephemeris", "golden_moon_longitude", moon.longitude, baseline.moon_longitude),
                ("houses", "golden_lagna_longitude", lagna.longitude, baseline.lagna_longitude),
            )
            for module, metric, actual, expected in comparisons:
                self.record(
                    fixture.id,
                    module,
                    metric,
                    "engine-baseline",
                    original,
                    actual=actual,
                    expected=expected,
                    unit="degrees",
                    tolerance=tol.longitude_degrees,
                )
            row(
                "lunar",
                "golden_moon_nakshatra_pada",
                "engine-baseline",
                f"{moon.nakshatra}/{moon.pada}",
                f"{baseline.moon_nakshatra}/{baseline.moon_pada}",
            )
            row("houses", "golden_lagna_sign", "engine-baseline", lagna.sign, baseline.lagna_sign)
        return chart

    def probe(self, case: Probe) -> None:
        values = case.inputs
        convention = " / ".join(values)[:220] or "Qualification register"
        unit: Unit = "category"
        actual: Value
        source = None
        match case.operation:
            case "availability":
                self.record(
                    case.id,
                    case.module,
                    case.id,
                    case.reference,
                    convention,
                    state=case.state,
                    reason=case.detail,
                )
                return
            case "civil_utc" | "gregorian" | "bs_date" | "bs_roundtrip":
                actual = _civil(case)
                if case.tolerance is not None:
                    unit = "seconds"
            case "julian_day":
                actual = utc_to_julian_day(_instant(values[0]))
                unit = "julian_days"
            case "longitude":
                actual = normalize_longitude(float(values[0]))
                unit = "degrees"
            case "house":
                actual = str(house_of(float(values[0]), float(values[1])))
            case "lunar_bin":
                index, _, pada = nakshatra_of(float(values[0]))
                actual = f"{index}/{pada}"
                convention = f"{values[0]}° / zero-based Nakshatra and one-based Pada"
            case "horizons_moon":
                with SWE_LOCK:
                    actual, _, source = _calc_single_body(
                        get_swe_engine(),
                        utc_to_julian_day(_instant(values[0])),
                        SE_MOON,
                        SEFLG_SWIEPH | SEFLG_SPEED,
                        "moon",
                        (c_double * 6)(),
                        create_string_buffer(256),
                    )
                unit = "degrees"
                convention = (
                    "Geocentric apparent tropical ecliptic of date, UT label, no refraction"
                )
            case "varga":
                actual = str(divisional_sign(Division(values[0]), Fraction(values[1])))
            case "stored_varga":
                result = divide_stored_longitude(Division(values[0]), float(values[1]))
                actual = ",".join(map(str, result.possible_signs))
                if case.state and actual == case.expected:
                    self.record(
                        case.id,
                        case.module,
                        case.operation,
                        case.reference,
                        convention,
                        actual=actual,
                        expected=case.expected,
                        state=case.state,
                        reason=case.detail,
                    )
                    # Score the contract separately from any unresolved classification.
                    self.record(
                        case.id,
                        case.module,
                        "stored_enclosure",
                        case.reference,
                        convention,
                        actual=actual,
                        expected=case.expected,
                    )
                    return
            case "dignity":
                actual = (
                    classify_dignity(values[0], int(values[1]), float(values[2])) or "unsupported"
                )
            case "moon_window":
                window = calculate_moon_window(
                    date.fromisoformat(values[0]), values[1], AyanamshaMode(values[2])
                )
                source = window.ephemeris_source
                if case.tolerance is not None:
                    actual, unit = float(window.duration_seconds), "seconds"
                else:
                    actual = (
                        f"{window.signs.status}/{window.nakshatras.status}/{window.padas.status}"
                    )
                    if window.padas.status == "uncertain":
                        self.record(
                            case.id,
                            case.module,
                            "unknown_time_pada",
                            case.reference,
                            convention,
                            actual=str(len(window.padas.possible)),
                            state="inconclusive",
                            reason="uncertain_birth_time",
                        )
            case "dasha":
                self.dasha(case, convention)
                return
            case "ingress":
                self.ingress(case, convention)
                return
            case "coverage":
                try:
                    calculate_positions(utc_to_julian_day(_instant(values[0])))
                    actual = "available"
                except EphemerisDateRangeError:
                    actual = "out_of_range"
        tolerance = case.tolerance
        if case.operation == "civil_utc" and isinstance(actual, str) and "T" not in actual:
            # Record an unexpected rejection as a failed contract, without inventing a time error.
            unit, tolerance = "category", None
        self.record(
            case.id,
            case.module,
            case.operation,
            case.reference,
            convention,
            actual=actual,
            expected=case.expected,
            unit=unit,
            tolerance=tolerance,
            source=source,
        )

    def dasha(self, case: Probe, convention: str) -> None:
        longitude, epoch, year, certainty, expected_balance = case.inputs
        year_days, birth = float(year), _instant(epoch)
        timeline = calculate_vimshottari(
            float(longitude),
            birth,
            year_days=year_days,
            time_certainty="approximate" if certainty == "approximate" else "exact",
        )
        periods = timeline.mahadashas
        opening, ending = periods[0], periods[-1]
        expected_lords = tuple("Ketu Venus Sun Moon Mars Rahu Jupiter Saturn Mercury".split())
        first = 1 if float(longitude) == 20 else 0
        active = timeline.active_at(opening.end_utc_exclusive)
        good_boundary = bool(
            active
            and active.mahadasha == periods[1]
            and timeline.active_at(ending.end_utc_exclusive) is None
        )

        def category(metric: str, actual: str, expected: str) -> None:
            self.record(
                case.id,
                "dasha",
                metric,
                case.reference,
                convention,
                actual=actual,
                expected=expected,
            )

        category(
            "opening_balance_years", str(timeline.initial_balance.remaining_years), expected_balance
        )
        category(
            "mahadasha_sequence",
            "/".join(period.lord for period in periods),
            "/".join((*expected_lords[first:], *expected_lords[:first])),
        )
        category(
            "antardasha_sequence",
            _yes(all(_rotates(period, expected_lords) for period in periods)),
            "yes",
        )
        category(
            "parent_child_chronology",
            _yes(_partition(periods) and all(_descendants(p) for p in periods)),
            "yes",
        )
        category("half_open_active_boundary", _yes(good_boundary), "yes")
        self.record(
            case.id,
            "dasha",
            "dasha_first_boundary",
            case.reference,
            convention,
            actual=(opening.end_utc_exclusive - birth).total_seconds() / 86400,
            expected=case.expected,
            unit="days",
            tolerance=case.tolerance,
        )
        self.record(
            case.id,
            "dasha",
            "dasha_cycle_days",
            case.reference,
            convention,
            actual=(ending.end_utc_exclusive - opening.start_utc).total_seconds() / 86400,
            expected=120 * year_days,
            unit="days",
            tolerance=0.000000001,
        )

    def ingress(self, case: Probe, convention: str) -> None:
        body, day, sign_from, sign_to = case.inputs
        start = datetime.combine(date.fromisoformat(day), time(), tzinfo=UTC)
        end = start + timedelta(days=1)
        one_minute = timedelta(minutes=1)
        events = find_ingresses(CelestialBody(body), start, end)
        match = [
            event
            for event in events
            if (event.from_sign_index, event.to_sign_index) == (int(sign_from), int(sign_to))
        ]
        starts_in = int(sign_from)
        bracket = next(_scan_ingress(body, start, starts_in, int(sign_to)), None)
        self.record(
            case.id,
            "transits",
            "ingress_event_count",
            case.reference,
            convention,
            actual=str(len(events)),
            expected="1" if bracket else "0",
        )
        if not bracket or len(match) != 1:
            self.record(
                case.id,
                "transits",
                "ingress_time",
                case.reference,
                convention,
                state="not_comparable",
                reason="reference_missing",
            )
            return
        event = match[0]
        self.record(
            case.id,
            "transits",
            "ingress_time",
            case.reference,
            convention,
            actual=event.at_utc.isoformat(),
            expected=bracket.isoformat(),
            unit="seconds",
            tolerance=case.tolerance,
            source=event.ephemeris_source,
        )
        half = event.at_utc
        split = (
            *find_ingresses(CelestialBody(body), start, half),
            *find_ingresses(CelestialBody(body), half, end),
        )
        for metric, agrees in (
            ("ingress_bracket", bracket - one_minute <= event.at_utc <= bracket),
            (
                "ingress_order_and_deduplication",
                tuple(e.event_id for e in split) == tuple(e.event_id for e in events)
                and len({e.event_id for e in events}) == len(events)
                and tuple(sorted(e.at_utc for e in events)) == tuple(e.at_utc for e in events),
            ),
        ):
            self.record(
                case.id,
                "transits",
                metric,
                case.reference,
                convention,
                actual=_yes(agrees),
                expected="yes",
            )


def chart_convention(fixture: ChartFixture) -> str:
    return (
        f"{fixture.ayanamsha} / {fixture.node} nodes / Whole Sign / "
        f"{fixture.year_days} day year / {fixture.certainty} time"
    )


def _combined_source(jd: float, fixture: ChartFixture) -> Source:
    sources = {
        reference.position(jd, body, fixture.ayanamsha, fixture.node)[2]
        for body in (*reference.PLANETS, "rahu")
    }
    return "mixed" if len(sources) > 1 else next(iter(sources))


def _same_chart(left: ChartFacts, right: ChartFacts) -> bool:
    # The chart identity retains its displayed local offset. Astronomy shares the UTC instant.
    return left.facts == right.facts and left.metadata.julian_day == right.metadata.julian_day


def _pada_index(degrees: float) -> int:
    return int((Fraction(str(degrees)) % 360) * 3 // 10)


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _instant(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Fixture instant requires explicit offset")
    return dt.astimezone(UTC)


def _civil(case: Probe) -> str:
    try:
        if case.operation == "civil_utc":
            day, clock, zone = case.inputs
            inputs = TimeInput(
                date=date.fromisoformat(day),
                time=time.fromisoformat(clock),
                timezone=zone,
                latitude=0.0,
                longitude=0.0,
            )
            return convert_local_to_utc_jd(inputs).datetime_utc.isoformat()
        entry = case.inputs[0]
        if case.operation == "gregorian":
            return parse_ad_date(entry).isoformat()
        if case.operation == "bs_date":
            return bs_to_ad(BikramSambatDate.parse(entry)).isoformat()
        return bs_to_ad(ad_to_bs(date.fromisoformat(entry))).isoformat()
    except (TimeConversionError, CalendarDateError) as exc:
        return exc.code


def _partition(periods: tuple[DashaPeriod, ...]) -> bool:
    return all(p.start_utc < p.end_utc_exclusive for p in periods) and all(
        previous.end_utc_exclusive == current.start_utc
        for previous, current in zip(periods, periods[1:])
    )


def _descendants(period: DashaPeriod) -> bool:
    children = period.children
    if not children:
        return period.level == "PD"
    return (
        len(children) == 9
        and _partition(children)
        and children[0].start_utc == period.start_utc
        and children[-1].end_utc_exclusive == period.end_utc_exclusive
        and all(_descendants(child) for child in children)
    )


def _rotates(parent: DashaPeriod, lords: tuple[str, ...]) -> bool:
    if parent.lord not in lords:
        return False
    start = lords.index(parent.lord)
    return tuple(p.lord for p in parent.children) == (*lords[start:], *lords[:start])


def _scan_ingress(body: str, start: datetime, before: int, after: int) -> Iterator[datetime]:
    def sign(at: datetime) -> int:
        raw, _, _ = reference.position(utc_to_julian_day(at), body, AyanamshaMode.LAHIRI)
        return int(raw // 30)

    previous = sign(start)
    for minute in range(1, 1441):
        at = start + timedelta(minutes=minute)
        current = sign(at)
        if (previous, current) == (before, after) and before != after:
            yield at
        previous = current
