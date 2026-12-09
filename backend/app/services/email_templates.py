"""Bilingual offline HTML and text for account security messages."""

from dataclasses import dataclass
from html import escape

from app.calc.transits import IngressEvent, StationEvent, TransitEventType
from app.core.config import MailSettings
from app.core.mailer import EmailMessage


@dataclass(frozen=True)
class AccountMailCopy:
    brand: str
    reset_subject: str
    reset_intro: str
    reset_action: str
    reset_expiry: str
    reset_unsolicited: str
    changed_subject: str
    changed_intro: str
    changed_unrecognized: str


_COPY = {
    "en": AccountMailCopy(
        brand="Kundali",
        reset_subject="Reset your Kundali password",
        reset_intro="A password reset was requested for your Kundali account.",
        reset_action="Reset your password",
        reset_expiry="This link expires {minutes} minutes after the request.",
        reset_unsolicited="If you did not request a reset, you can ignore this email.",
        changed_subject="Your Kundali password changed",
        changed_intro=(
            "Your Kundali account password was changed. "
            "Use the new password the next time you sign in."
        ),
        changed_unrecognized=(
            "If you did not make this change, open Kundali and request a password reset "
            "to secure your account."
        ),
    ),
    "ne": AccountMailCopy(
        brand="कुण्डली",
        reset_subject="कुण्डलीको पासवर्ड रिसेट गर्नुहोस्",
        reset_intro="तपाईंको कुण्डली खाताको पासवर्ड रिसेट गर्न अनुरोध गरिएको छ।",
        reset_action="पासवर्ड रिसेट गर्नुहोस्",
        reset_expiry="अनुरोध गरेको {minutes} मिनेटपछि यो लिङ्कको म्याद सकिन्छ।",
        reset_unsolicited="तपाईंले अनुरोध गर्नुभएको थिएन भने यो इमेल बेवास्ता गर्न सक्नुहुन्छ।",
        changed_subject="कुण्डलीको पासवर्ड बदलियो",
        changed_intro=(
            "तपाईंको कुण्डली खाताको पासवर्ड बदलिएको छ। अर्को पटक साइन इन गर्दा नयाँ पासवर्ड प्रयोग गर्नुहोस्।"
        ),
        changed_unrecognized=(
            "तपाईंले पासवर्ड बदल्नुभएको थिएन भने, खाता सुरक्षित गर्न कुण्डली खोलेर "
            "पासवर्ड रिसेट गर्ने अनुरोध गर्नुहोस्।"
        ),
    ),
}
_NE_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def account_email(
    settings: MailSettings, *, recipient: str, language: str, reset_token: str | None = None
) -> EmailMessage:
    locale = "ne" if language == "ne" else "en"
    copy = _COPY[locale]
    minutes = str(settings.RESET_TOKEN_EXPIRE_MINUTES)
    if locale == "ne":
        minutes = minutes.translate(_NE_DIGITS)
    link_html = ""
    closing: tuple[str, ...]
    text_parts: tuple[str, ...]
    if reset_token is None:
        subject = copy.changed_subject
        intro = copy.changed_intro
        closing = (copy.changed_unrecognized,)
        text_parts = (copy.brand, subject, intro, *closing)
    else:
        if settings.KUNDALI_FRONTEND_ORIGIN is None:
            raise ValueError("Email frontend origin unavailable")
        link = f"{settings.KUNDALI_FRONTEND_ORIGIN}/auth/reset-password#token={reset_token}"
        subject = copy.reset_subject
        intro = copy.reset_intro
        closing = (copy.reset_expiry.format(minutes=minutes), copy.reset_unsolicited)
        text_parts = (copy.brand, subject, intro, f"{copy.reset_action}\n{link}", *closing)
        link_html = (
            f'<p><a href="{escape(link, quote=True)}" '
            'style="display:inline-block;padding:12px 18px;'
            'color:#fff9f0;background:#502625;border-radius:4px;text-decoration:underline">'
            f"{escape(copy.reset_action)}</a></p>"
        )
    ending = "".join(f"<p>{escape(line)}</p>" for line in closing)
    body = f"""<!doctype html>
<html lang="{locale}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>{escape(subject)}</title></head>
<body style="margin:0;background:#f8f3e9;color:#2b1e1a;font:16px/1.65 Arial,sans-serif">
<main style="max-width:34em;margin:auto;padding:28px">
<p style="color:#502625;font-weight:bold">{escape(copy.brand)}</p>
<h1 style="color:#502625;font-size:25px;line-height:1.4">{escape(subject)}</h1>
<p>{escape(intro)}</p>{link_html}{ending}
</main></body></html>"""
    return EmailMessage(
        recipient=recipient,
        sender=settings.MAIL_FROM,
        reply_to=settings.MAIL_REPLY_TO,
        subject=subject,
        text="\n\n".join(text_parts),
        html=body,
    )


_TRANSIT_BODIES_NE = {
    "sun": "सूर्य",
    "moon": "चन्द्रमा",
    "mars": "मङ्गल",
    "mercury": "बुध",
    "jupiter": "बृहस्पति",
    "venus": "शुक्र",
    "saturn": "शनि",
    "rahu": "राहु",
    "ketu": "केतु",
}
_TRANSIT_SIGNS = {
    "en": (
        "Aries",
        "Taurus",
        "Gemini",
        "Cancer",
        "Leo",
        "Virgo",
        "Libra",
        "Scorpio",
        "Sagittarius",
        "Capricorn",
        "Aquarius",
        "Pisces",
    ),
    "ne": ("मेष", "वृष", "मिथुन", "कर्कट", "सिंह", "कन्या", "तुला", "वृश्चिक", "धनु", "मकर", "कुम्भ", "मीन"),
}


def transit_email(
    settings: MailSettings,
    *,
    recipient: str,
    language: str,
    event: IngressEvent | StationEvent,
) -> EmailMessage:
    """Render validated global transit facts without any personal chart context."""
    locale = "ne" if language == "ne" else "en"
    nepali = locale == "ne"
    planet = _TRANSIT_BODIES_NE[event.body] if nepali else event.body.value.capitalize()
    if isinstance(event, IngressEvent):
        signs = _TRANSIT_SIGNS[locale]
        previous, current = signs[event.from_sign_index], signs[event.to_sign_index]
        event_label = "राशि प्रवेश" if nepali else "Sign ingress"
        detail = f"{previous} बाट {current} मा प्रवेश" if nepali else f"{previous} to {current}"
    elif event.event_type == TransitEventType.STATION_DIRECT:
        event_label = "मार्गी स्थिर बिन्दु" if nepali else "Direct station"
        detail = "वक्रीबाट मार्गी गतिमा" if nepali else "Retrograde to direct motion"
    else:
        event_label = "वक्री स्थिर बिन्दु" if nepali else "Retrograde station"
        detail = "मार्गीबाट वक्री गतिमा" if nepali else "Direct to retrograde motion"
    subject = f"{planet} · {event_label}"
    timestamp = event.at_utc.isoformat(timespec="milliseconds").removesuffix("+00:00") + " UTC"
    ephemeris = "Swiss Ephemeris" if event.ephemeris_source == "swieph" else "Moshier"
    provenance = f"{ephemeris} · {event.ayanamsha} · {event.node_type}"
    if nepali:
        provenance = f"गणना · {provenance}"
        preferences = "इमेल प्राथमिकता बदल्न कुण्डलीमा साइन इन गरेर सूचनाहरू खोल्नुहोस्।"
    else:
        provenance = f"Calculation · {provenance}"
        preferences = "To change email preferences, sign in to Kundali and open Notifications."
    brand = _COPY[locale].brand
    parts = (detail, timestamp, provenance, preferences)
    paragraphs = "".join(f"<p>{escape(part)}</p>" for part in parts)
    html = f"""<!doctype html>
<html lang="{locale}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>{escape(subject)}</title></head>
<body style="margin:0;background:#f8f3e9;color:#2b1e1a;font:16px/1.65 Arial,sans-serif">
<main style="max-width:34em;margin:auto;padding:28px">
<p style="color:#502625;font-weight:bold">{escape(brand)}</p>
<h1 style="color:#502625;font-size:25px;line-height:1.4">{escape(subject)}</h1>
{paragraphs}</main></body></html>"""
    return EmailMessage(
        recipient=recipient,
        sender=settings.MAIL_FROM,
        reply_to=settings.MAIL_REPLY_TO,
        subject=subject,
        text="\n\n".join((brand, subject, *parts)),
        html=html,
    )
