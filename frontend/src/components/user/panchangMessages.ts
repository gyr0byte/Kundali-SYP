import { NAKSHATRA_NE } from "@/lib/kundali/constants";
import type { Locale } from "@/lib/kundali/types";
import type { PanchangLimb, PanchangValue } from "@/lib/api/panchang";

export const panchangMessages = {
  en: {
    title: "Panchang", intro: "Explore daily Panchang and planetary transits in your time zone.",
    demo: "Local academic demonstration. Times and transitions are provisional Swiss Lahiri calculations. Official Nepal Panchang conformity and complete transition coverage remain unverified.",
    checking: "Checking Panchang availability…", unavailable: "Panchang is unavailable.",
    calendar: "Calendar", ad: "Gregorian AD", bs: "Bikram Sambat", date: "Date (YYYY-MM-DD)",
    place: "Location and time zone", sample: "Use Kathmandu reference coordinates", lat: "Latitude (°)", lon: "Longitude (°)",
    zone: "IANA time zone", calculate: "Calculate Panchang", loading: "Calculating Panchang…",
    previous: "Previous day", next: "Next day", coordinateError: "Enter a latitude from −90 to 90 and a longitude from −180 to 180.",
    authError: "Sign in again to calculate Panchang.",
    dateError: "Check the date and selected calendar. AD covers 1801–2198. The supported BS table covers 1975–2083 with some disputed months excluded.",
    zoneError: "Enter a valid IANA time zone, for example Asia/Kathmandu.",
    skippedDate: "This civil date did not occur in the chosen time zone.",
    busy: "Panchang is busy. Try again shortly.", sourceError: "The pinned Swiss Ephemeris source could not be verified.",
    error: "Unable to calculate Panchang. Check the date and location and try again.",
    sunrise: "Calculated sunrise", sunset: "Calculated sunset", horizon: "Solar horizon candidates",
    horizonNote: "Visible upper limb, flat horizon, sea-level observer, Swiss standard refraction with automatic pressure and 15°C. Observed times depend on local terrain and conditions.",
    horizonAbsent: "No candidate crossing was found within this civil day.",
    horizonUncertain: "Too close to the civil-day boundary to assign a candidate.",
    horizonError: "The candidate calculation is unavailable.",
    atSunrise: "At calculated sunrise", reference: "Civil reference instant",
    referenceNote: "The reference instant is the midpoint of the longest UTC span of the selected civil day.",
    noSunrisePoint: "Sunrise-based elements are unavailable for this date and location.",
    pointNote: "An element is withheld if samples one minute on either side of the instant give different classifications.",
    uncertain: "Withheld near a boundary", vara: "Vara (civil weekday)",
    limbs: { tithi: "Tithi", nakshatra: "Nakshatra", yoga: "Nitya Yoga", karana: "Karana" },
    weekdays: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    shukla: "Shukla Paksha", krishna: "Krishna Paksha", local: "Local", utc: "UTC",
    transitions: "Provisional transitions within the civil day", transitionNote: "A grid of Swiss Ephemeris samples locates candidate crossings. The time bracket describes numerical refinement. Astronomical accuracy and complete coverage are unqualified.",
    noTransitions: "The scan detected no crossings.", scanUnavailable: "The numerical transition estimate was unavailable.",
    timeBracket: "Numerical bracket", boundary: "A candidate near a civil-day boundary was withheld or could not be assigned.",
    order: "Some numerical brackets overlap. Their relative order is uncertain.",
    methodology: "Calculation methodology and sources", models: "Method identifiers", files: "Ephemeris file SHA-256", grid: "Sampling step (seconds)", root: "Maximum root bracket (seconds)",
    versions: "Swiss Ephemeris, binding and file release", dateSource: "IANA data, BS table and time basis",
  },
  ne: {
    title: "पञ्चाङ्ग", intro: "आफ्नो समय क्षेत्रमा दैनिक पञ्चाङ्ग र ग्रह गोचर हेर्नुहोस्।",
    demo: "स्थानीय शैक्षिक प्रदर्शन। समय र अङ्ग परिवर्तन Swiss Lahiri गणनामा आधारित प्रारम्भिक नतिजा हुन्। नेपालको आधिकारिक पञ्चाङ्गसँगको मिलान र सबै परिवर्तन समेटिएको कुरा पुष्टि हुन बाँकी छ।",
    checking: "पञ्चाङ्ग उपलब्ध छ कि छैन भनी जाँच गर्दै…", unavailable: "पञ्चाङ्ग उपलब्ध छैन।",
    calendar: "पात्रो", ad: "इस्वी संवत्", bs: "विक्रम संवत्", date: "मिति (वर्ष-महिना-दिन)",
    place: "स्थान र समय क्षेत्र", sample: "काठमाडौंको सन्दर्भ निर्देशाङ्क प्रयोग गर्नुहोस्", lat: "अक्षांश (°)", lon: "देशान्तर (°)",
    zone: "IANA समय क्षेत्र", calculate: "पञ्चाङ्ग गणना गर्नुहोस्", loading: "पञ्चाङ्ग गणना गर्दै…",
    previous: "अघिल्लो दिन", next: "अर्को दिन", coordinateError: "अक्षांश −९० देखि ९० र देशान्तर −१८० देखि १८० भित्र राख्नुहोस्।",
    authError: "पञ्चाङ्ग गणना गर्न फेरि प्रवेश गर्नुहोस्।",
    dateError: "छानेको मिति र पात्रो जाँच्नुहोस्। इस्वी संवत् १८०१–२१९८ र विक्रम संवत् १९७५–२०८३ सम्म उपलब्ध छ। विवादित केही महिना समावेश छैनन्।",
    zoneError: "मान्य IANA समय क्षेत्र लेख्नुहोस्, जस्तै Asia/Kathmandu।",
    skippedDate: "यो मिति छानिएको समय क्षेत्रमा परेको थिएन।",
    busy: "पञ्चाङ्ग गणना व्यस्त छ। केही बेरमा फेरि प्रयास गर्नुहोस्।", sourceError: "तोकिएको Swiss Ephemeris स्रोत पुष्टि गर्न सकिएन।",
    error: "पञ्चाङ्ग गणना गर्न सकिएन। मिति र स्थान जाँचेर फेरि प्रयास गर्नुहोस्।",
    sunrise: "गणना गरिएको सूर्योदय", sunset: "गणना गरिएको सूर्यास्त", horizon: "क्षितिजमा सूर्यको गणना",
    horizonNote: "सूर्यको देखिने माथिल्लो किनार, समतल क्षितिज र समुद्र सतहको अवलोकन बिन्दु प्रयोग भएका छन्। Swiss को मानक वक्रीभवनमा स्वचालित वायुदाब र १५°C प्रयोग गरिएको छ। देखिने वास्तविक समय भूभाग र स्थानीय अवस्थाअनुसार फरक पर्छ।",
    horizonAbsent: "यो स्थानीय दिनमा सूर्योदय वा सूर्यास्तको सम्बन्धित क्षण भेटिएन।",
    horizonUncertain: "स्थानीय दिनको सीमासँग धेरै नजिक भएकाले समय छुट्याउन सकिएन।",
    horizonError: "सम्बन्धित समयको गणना उपलब्ध छैन।",
    atSunrise: "गणना गरिएको सूर्योदयमा", reference: "स्थानीय दिनको सन्दर्भ क्षण",
    referenceNote: "छानिएको स्थानीय दिनको सबैभन्दा लामो UTC समयखण्डको मध्यबिन्दु सन्दर्भ क्षण हो।",
    noSunrisePoint: "यो मिति र स्थानका लागि सूर्योदयमा आधारित अङ्गहरू उपलब्ध छैनन्।",
    pointNote: "सन्दर्भ क्षणको एक मिनेट अगाडि र पछाडिका नमुनामा फरक वर्ग देखिएमा त्यो अङ्ग देखाइँदैन।",
    uncertain: "सीमाको नजिक भएकाले उपलब्ध छैन", vara: "वार (स्थानीय साताको दिन)",
    limbs: { tithi: "तिथि", nakshatra: "नक्षत्र", yoga: "नित्य योग", karana: "करण" },
    weekdays: ["सोमबार", "मङ्गलबार", "बुधबार", "बिहीबार", "शुक्रबार", "शनिबार", "आइतबार"],
    shukla: "शुक्ल पक्ष", krishna: "कृष्ण पक्ष", local: "स्थानीय", utc: "UTC",
    transitions: "स्थानीय दिनभित्रका अनुमानित अङ्ग परिवर्तन", transitionNote: "Swiss Ephemeris का नमुनाबाट सम्भावित अङ्ग परिवर्तन खोजिन्छ। देखाइएको समय अन्तराल सङ्ख्यात्मक गणनाको हो। खगोलीय शुद्धता र सबै परिवर्तन समेटिएको कुरा पुष्टि हुन बाँकी छ।",
    noTransitions: "लिइएका नमुनामा अङ्ग परिवर्तन भेटिएन।", scanUnavailable: "अङ्ग परिवर्तनको सङ्ख्यात्मक अनुमान उपलब्ध भएन।",
    timeBracket: "गणितीय समय अन्तराल", boundary: "स्थानीय दिनको सीमासँग नजिकको सम्भावित परिवर्तन देखाउन वा दिनमा तोक्न सकिएन।",
    order: "केही समय अन्तराल एकअर्कामाथि पर्छन्। तिनको क्रम अनिश्चित छ।",
    methodology: "गणना विधि र स्रोत", models: "विधि पहिचान", files: "इफेमेरिस फाइल SHA-256", grid: "नमुना अन्तर (सेकेन्ड)", root: "अधिकतम गणितीय समय अन्तराल (सेकेन्ड)",
    versions: "Swiss Ephemeris, बाइन्डिङ र फाइल संस्करण", dateSource: "IANA डेटा, विक्रम संवत् तालिका र समय आधार",
  },
};

const tithis = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पञ्चमी", "षष्ठी", "सप्तमी", "अष्टमी", "नवमी", "दशमी", "एकादशी", "द्वादशी", "त्रयोदशी", "चतुर्दशी"];
const yogas = ["विष्कम्भ", "प्रीति", "आयुष्मान्", "सौभाग्य", "शोभन", "अतिगण्ड", "सुकर्मा", "धृति", "शूल", "गण्ड", "वृद्धि", "ध्रुव", "व्याघात", "हर्षण", "वज्र", "सिद्धि", "व्यतिपात", "वरीयान्", "परिघ", "शिव", "सिद्ध", "साध्य", "शुभ", "शुक्ल", "ब्रह्म", "इन्द्र", "वैधृति"];
const karanas: Record<string, string> = {
  kimstughna: "किंस्तुघ्न", bava: "बव", balava: "बालव", kaulava: "कौलव", taitila: "तैतिल",
  gara: "गर", vanija: "वणिज", vishti: "विष्टि", shakuni: "शकुनि", chatushpada: "चतुष्पद", naga: "नाग",
};
const stars = Object.fromEntries(Object.entries(NAKSHATRA_NE).map(([name, value]) => [name.toLowerCase().replaceAll(" ", "_"), value]));

export function panchangValueLabel(limb: PanchangLimb, value: PanchangValue, locale: Locale) {
  const english = value.id.replaceAll("_", " ").replace(/\b\w/g, first => first.toUpperCase());
  const nepali = limb === "tithi" ? (value.ordinal === 15
    ? value.paksha === "shukla" ? "पूर्णिमा" : "औँसी"
    : tithis[(value.ordinal ?? 0) - 1])
    : limb === "yoga" ? yogas[value.index] : limb === "karana" ? karanas[value.id] : stars[value.id];
  const name = locale === "ne" ? nepali ?? english : english;
  return value.paksha ? `${name} · ${panchangMessages[locale][value.paksha]}` : name;
}
