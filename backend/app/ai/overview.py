"""One authorized projection, at most one derived chart and two explanation targets."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

from app.ai.chart_tools import Context
from app.ai.overview_scope import Topic
from app.ai.schemas import Locale
from app.ai.tool_scope import Operation, natal, operation
from app.api.schemas.chat import ChatPart, ChatSnapshotContext, Overview, SupportedChatPart
from app.api.schemas.transit import TransitSettings
from app.calc.dasha import CYCLE_YEARS, nominal_years
from app.calc.dignity import sign_lord
from app.calc.divisional import Division
from app.calc.ephemeris import CelestialBody
from app.calc.facts import ChartFactLagna, ChartFactPlacement
from app.calc.houses import house_of, sign_name, sign_of
from app.services.divisional_service import derive_snapshot_division
from app.services.transit_service import run_transit_calculation, transit_positions

_TITLES = {
    "birth": ("Birth chart", "जन्म कुण्डली"),
    "placements": ("Natal placements", "जन्मकालीन ग्रहस्थिति"),
    "career": ("Career exploration", "पेसासँग सम्बन्धित स्थान"),
    "education": ("Education exploration", "शिक्षासँग सम्बन्धित स्थान"),
    "relationships": ("Relationships", "सम्बन्ध"),
    "periods": ("Vimshottari periods", "विंशोत्तरी दशा"),
    "dignity": ("Planetary dignity", "ग्रहको अवस्था"),
    "transits": ("Current transits", "हालको गोचर"),
    "house": ("Whole-sign house", "राशि अनुसार भाव"),
    "ruler": ("House ruler", "भावको स्वामी"),
    "ruler_dignity": ("Ruler’s dignity", "भाव स्वामीको अवस्था"),
    "planet": ("Natal placement", "जन्मकालीन स्थिति"),
    "D9": ("D9 · Navamsha", "D9 · नवांश"),
    "D10": ("D10 · Dashamsha", "D10 · दशांश"),
}
_NE = dict(
    zip(
        "Sun Moon Mars Mercury Jupiter Venus Saturn Rahu Ketu Aries Taurus "
        "Gemini Cancer Leo Virgo Libra Scorpio Sagittarius Capricorn "
        "Aquarius Pisces exalted debilitated moolatrikona own_sign friend "
        "neutral enemy".split(),
        "सूर्य चन्द्रमा मङ्गल बुध बृहस्पति शुक्र शनि राहु केतु मेष वृष "
        "मिथुन कर्क सिंह कन्या तुला वृश्चिक धनु मकर कुम्भ मीन उच्च नीच "
        "मूलत्रिकोण स्वराशि मित्र सम शत्रु".split(),
        strict=True,
    )
)


def nepali_label(value: str) -> str:
    return _NE[value]


@dataclass(frozen=True)
class ReadingPlan:
    facts: Overview
    explanations: tuple[Operation, ...]


def _periods(ctx: Context, full: bool, ne: bool) -> list[str]:
    d = ctx.dasha
    if (
        not d
        or not ctx.evidence.current_dasha_lookup
        or not d.lookup.periods
        or not ctx.evidence.dashas[0].timing
    ):
        return ["हालको दशा उपलब्ध छैन।" if ne else "Current periods unavailable."]
    active = d.lookup.periods
    lines = []
    years = 1.0
    parent = ""
    for i, p in enumerate((active.mahadasha, active.antardasha, active.pratyantardasha)):
        if i == 2 and not full:
            break
        lord = _NE[p.lord] if ne else p.lord
        level = (
            ("Mahadasha", "Antardasha", "Pratyantardasha"),
            ("महादशा", "अन्तर्दशा", "प्रत्यन्तर्दशा"),
        )[ne][i]
        years *= nominal_years(p.lord) / (CYCLE_YEARS if i else 1)
        label = f"{parent}{lord} {level}"
        parent = f"{lord} → "
        end = p.end_utc_exclusive
        if full:
            days = (end - ctx.now).total_seconds() / 86400
            span = f"[{p.start_utc.isoformat()}, {end.isoformat()})"
            detail = (
                f"पूरा {years:.6g} वर्ष · बाँकी ≈ {days:.6g} दिन"
                if ne
                else f"nominal {years:.6g} years · ≈ {days:.6g} days left"
            )
            lines.append(f"{label} · {span} · {detail}")
        else:
            lines.append(
                f"{label} · " + ("अन्त्य (समावेश छैन) " if ne else "exclusive end ") + end.isoformat()
            )
    if full:
        b = d.initial_balance
        balance = b.remaining_years.numerator / b.remaining_years.denominator
        lines.append(
            f"जन्ममा {_NE[b.lord]}को बाँकी दशा ≈ {balance:.6g} वर्ष। एक वर्ष "
            f"{d.year_days} दिन। अन्तिम क्षण समावेश छैन।"
            if ne
            else f"At birth · {b.lord} balance ≈ {balance:.6g} years. One year is "
            f"{d.year_days} days. End instants are excluded."
        )
    return lines


# Editorial relevance is narrower than astrological applicability. These exact
# revisions discuss learning or intelligence. Other placements remain available
# when asked about directly, including Mercury for a seventh-house ruler.
_HOUSE_LESSON = {"career": "tenth-house", "education": "fourth-house"}
_STUDY = {"mercury-house-1", "mercury-house-4"}


def relevant_lesson(kind: str, language: Locale, house: str, placement: str) -> bool:
    lesson = _HOUSE_LESSON.get(kind)
    if not lesson or house != f"kundali-jataka-packet-{language}@1/{lesson}@1":
        return False
    keys = _STUDY | {"jupiter-house-5"} if kind == "education" else _STUDY
    return any(placement == f"kundali-phase2-placements-{language}@1/{key}@1" for key in keys)


def compose_topic(overview: Overview, parts: tuple[ChatPart, ...], language: Locale) -> Overview:
    """Frame the exact released passages without changing the quoted material."""
    kind = overview.topic.kind
    if kind not in {"career", "education", "relationships"}:
        return overview
    citations = [
        p.citation.citation_id for p in parts if isinstance(p, SupportedChatPart) and p.citation
    ]
    ne = language == "ne"
    if len(citations) == 2 and relevant_lesson(kind, language, *citations):
        if kind == "career":
            note = (
                "दशौँ भावको पाठमा पेसा र ज्ञान [1] अनि बुधको स्थानबारेको पाठमा "
                "सिकाइ [2] उल्लेख छन्। "
                "आफ्नो काममा के सिक्न चाहनुहुन्छ? यी पाठले जागिर वा बढुवा तय गर्दैनन्।"
                if ne
                else "The tenth house connects work with knowledge [1]. The "
                "passage about its ruler Mercury describes learning [2]. "
                "What would you like to learn in your work? These themes cannot "
                "identify a job or predict a promotion."
            )
        else:
            jupiter = citations[1].endswith("/jupiter-house-5@1")
            theme = (
                (
                    "Jupiter’s placement is associated with intelligence [2].",
                    "बृहस्पतिको स्थानलाई बुद्धिसँग जोडिएको छ [2]।",
                )
                if jupiter
                else (
                    "Mercury’s placement is associated with learning [2].",
                    "बुधको स्थानलाई सिकाइसँग जोडिएको छ [2]।",
                )
            )[ne]
            note = (
                "चौथो भावको पाठले घर, सुख र शिक्षालाई सँगै राख्छ [1]। कहाँ पढ्दा "
                "तपाईंलाई सजिलो हुन्छ? "
                f"{theme} यी पाठले क्षमता नाप्दैनन् वा नतिजा बताउँदैनन्।"
                if ne
                else "The fourth house groups home and comfort with education "
                "[1]. Where do you find it easiest to study? "
                f"{theme} Neither passage measures ability or predicts exam results."
            )
    elif kind == "relationships":
        note = (
            "सातौँ भाव र यसको स्वामीको स्थान गणना गर्न सकिन्छ। यसबाट दुई "
            "व्यक्तिको मेल वा सम्बन्धको भविष्य बताउने स्वीकृत व्याख्या छैन।"
            if ne
            else "I can locate your seventh house and its ruler. I have no "
            "approved reading that uses these placements to assess compatibility or "
            "predict how a relationship will unfold."
        )
    else:
        note = (
            "भाव र यसको स्वामीको स्थान गणना गरिएको हो। यी स्थानबाट व्यक्तिगत "
            "निष्कर्ष निकाल्न पर्याप्त सान्दर्भिक पाठ छैन।"
            if ne
            else "The house and its ruler’s position are calculated. I don’t "
            "have enough relevant material to interpret them together for you."
        )
    return overview.model_copy(update={"limitation": note})


def build_overview(ctx: Context, topic: Topic, language: Locale) -> ReadingPlan:
    s = ctx.snapshot
    chart = s.chart
    settings = chart.settings
    kind = topic.kind
    ne = language == "ne"

    def name(value: str) -> str:
        return _NE.get(value, value) if ne else value.replace("_", " ")

    facts = {str(p.planet): p for p in ctx.evidence.placements}
    (lagna,) = (p for p in chart.facts if isinstance(p, ChartFactLagna))
    if (
        not s.is_current_profile_revision
        or settings.house_system != "whole_sign"
        or set(facts) != {body.value.title() for body in CelestialBody}
        or lagna.sign_index != sign_of(lagna.longitude)
        or lagna.sign != sign_name(lagna.sign_index)
        or any(
            p.sign_index != sign_of(p.longitude)
            or p.sign != sign_name(p.sign_index)
            or p.house != house_of(p.longitude, lagna.longitude)
            for p in chart.facts
            if isinstance(p, ChartFactPlacement)
        )
    ):
        raise ValueError("Inconsistent whole-sign geometry")

    def placement(body: str) -> str:
        p = facts[body]
        label = "भाव" if ne else "house"
        dignity = f" · {name(p.dignity)}" if p.dignity else ""
        return f"{name(body)} · {name(str(p.sign))} · {label} {p.house}{dignity}"

    lines: list[str] = []
    targets: list[Operation] = []
    instant: datetime | None = ctx.now if topic.timed else None
    method = (
        f"{chart.engine_version} · {settings.ayanamsha.value} · "
        f"{settings.node_type.value} · whole_sign"
    )
    limit = (
        "पूर्ण बल, दृष्टि, युति वा योग जाँचिएको छैन। अलग विवरणबाट संयुक्त फल निकाल्न मिल्दैन।"
        if ne
        else "Full strength, aspects, conjunctions and Yogas are unverified. "
        "Separate descriptions cannot establish a combined outcome."
    )
    if kind in {"D9", "D10"}:
        division = derive_snapshot_division(s, Division(kind.lower()))
        method += f" · {division.method}"
        for pos in division.placements:
            sign = (
                name(sign_name(pos.sign_index))
                if pos.status in {"established", "conditional"}
                and pos.sign_index is not None
                and pos.possible_signs == (pos.sign_index,)
                else ("अनिश्चित" if ne else "uncertain")
            )
            lines.append(f"{name(pos.body.value.title())} · {sign}")
        limit = (
            "वर्ग कुण्डलीका राशि मात्र। जन्मराशिको अर्थ यहाँ लागू गरिएको छैन।"
            if ne
            else "Divisional signs only. Natal interpretations do not transfer to this division."
        )
    elif kind == "transits":
        options = TransitSettings(ayanamsha=settings.ayanamsha, node_type=settings.node_type)
        sky = asyncio.run(run_transit_calculation(lambda: transit_positions(ctx.now, options)))
        if sky.at_utc != ctx.now or sky.settings != options:
            raise ValueError("Stale transit")
        instant = sky.at_utc
        method += f" · {sky.engine_version} · {sky.ephemeris_source}"
        lines = [
            f"{name(p.body.value.title())} · {name(sign_name(p.sign_index))}" for p in sky.positions
        ]
        limit = (
            "यी अहिलेका निरयण राशि हुन्। गोचरको फल निर्धारण गरिएको छैन।"
            if ne
            else "Current sidereal positions only. These signs establish no transit effects."
        )
    elif number := topic.house_number:
        idx = (lagna.sign_index + number - 1) % 12
        ruler = sign_lord(idx)
        occupants = [body for body, p in facts.items() if p.house == number]
        names = ", ".join(map(name, occupants)) or ("खाली" if ne else "none")
        sign = name(sign_name(idx))
        lines = [
            f"भाव {number} · {sign} · ग्रहहरू {names}"
            if ne
            else f"House {number} · {sign} · occupants {names}",
            ("राशिको स्वामी " if ne else "Sign ruler ") + placement(ruler),
        ]
        if kind == "career":
            lines.extend(placement(p) for p in ("Saturn", "Sun") if p != ruler)
        if kind == "ruler_dignity":
            targets = [natal(ruler, "dignity", True)]
        elif ctx.explain_house == number:
            # Teach the house separately from the sign ruler's verified placement.
            targets = [operation("get_house_details", house=number), natal(ruler, "house", True)]
        elif kind != "ruler":
            candidates = [ruler, *occupants]
            if kind == "career":
                candidates.extend(["Saturn", "Sun"])
            targets = [natal(p, "house", True) for p in dict.fromkeys(candidates)][:2]
        limit = (
            "भाव र स्वामी अध्ययनका लागि छानिएका हुन्। बल र स्वामीको फल "
            "प्रमाणित छैन। एउटै भावले युति वा व्यक्तिगत फल पुष्टि गर्दैन।"
            if ne
            else "The house and ruler are starting points for study. Strength and "
            "rulership effects are unverified. Sharing a house establishes "
            "neither a conjunction nor a personal outcome."
        )
    elif kind == "dignity":
        for body, p in facts.items():
            if p.dignity:
                lines.append(placement(body))
                if (
                    p.dignity in {"exalted", "debilitated", "own_sign", "moolatrikona"}
                    and len(targets) < 2
                ):
                    targets.append(natal(body, "dignity", True))
        limit = (
            "राहु र केतुको अवस्था तथा पूर्ण ग्रहबल जाँचिएको छैन।"
            if ne
            else "Degree-based classifications only. Node dignity and overall "
            "strength are unavailable."
        )
    elif kind != "periods":
        if not topic.planet:
            lines.append(("लग्न " if ne else "Ascendant ") + name(lagna.sign))
        lines.extend(placement(body) for body in facts if not topic.planet or body == topic.planet)
        body = topic.planet or "Moon"
        star = facts[body]
        if kind != "placements":
            lines.append(
                f"{name(body)} · {star.nakshatra or '—'} · "
                + ("चरण " if ne else "Pada ")
                + str(star.pada or "—")
            )
        targets = [
            natal(body, "sign", True),
            natal(body, "nakshatra" if body == "Moon" else "house", True),
        ]
    if topic.timed:
        method += f" · vimshottari-v1 · {settings.year_days} d/y"
        lines.extend(_periods(ctx, kind == "periods", ne))
        if kind == "periods":
            limit = (
                "दशाको समयले जीवनका घटना पुष्टि गर्दैन।"
                if ne
                else "These intervals do not establish life events."
            )
            if ctx.evidence.current_dasha_lookup:
                targets = [operation("get_active_dasha", level="MD")]
    return ReadingPlan(
        Overview(
            topic=topic,
            title=_TITLES[kind][ne],
            lines=tuple(lines),
            limitation=limit,
            method=method,
            evaluated_at=instant,
            snapshot=ChatSnapshotContext(
                snapshot_id=s.snapshot_id,
                is_current_profile_revision=True,
                time_certainty=s.time_certainty,
            ),
        ),
        tuple(targets),
    )
