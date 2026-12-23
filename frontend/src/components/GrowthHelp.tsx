"use client";

import { useState } from "react";
import type { Locale } from "@/lib/kundali/types";

const articles = [
  ["Getting started","सुरु गर्ने तरिका",
    "Register, sign in and choose the personal workspace. Free access needs no referral, promotion or payment.",
    "दर्ता गरेर साइन इन गर्नुहोस् र व्यक्तिगत कार्यक्षेत्र रोज्नुहोस्। निःशुल्क पहुँचका लागि निमन्त्रणा, छुट वा भुक्तानी चाहिँदैन।"],
  ["Birth profiles and charts","जन्म विवरण र कुण्डली",
    "In Profiles, check the calendar, birth date, local time and place. Apply changes and recompute. Check the time zone and calculation settings before comparing charts.",
    "प्रोफाइलमा पात्रो, जन्ममिति, स्थानीय समय र स्थान जाँच्नुहोस्। परिवर्तन लागू गरी पुनः गणना गर्नुहोस्। तुलना गर्नुअघि समय क्षेत्र र गणना सेटिङ जाँच्नुहोस्।"],
  ["What if the time is uncertain?","जन्म समय निश्चित छैन भने के गर्ने?",
    "Choose approximate or unknown time instead of guessing. Time-sensitive results may be withheld. A Moon sign or nakshatra can change during the day.",
    "समय अनुमान गरेर भर्नुको सट्टा अनुमानित वा अज्ञात रोज्नुहोस्। समयसँग सम्बन्धित केही नतिजा नदेखिन सक्छन्। दिनभरिमा चन्द्र राशि वा नक्षत्र फेरिन सक्छ।"],
  ["Kundali Milan","कुण्डली मिलान",
    "In the academic demo, compare two profiles. Review unavailable Kootas and time uncertainty before reading the score. A score cannot decide a relationship.",
    "शैक्षिक नमुनामा दुई प्रोफाइल तुलना गर्नुहोस्। अङ्क हेर्नुअघि अनुपलब्ध कूट र समयको अनिश्चितता जाँच्नुहोस्। अङ्कले सम्बन्धको निर्णय गर्न सक्दैन।"],
  ["Panchang and transits","पञ्चाङ्ग र गोचर",
    "Where enabled, check the date and location for Panchang. Review transit subscriptions and the in-app inbox. This demo sends no external alerts.",
    "उपलब्ध हुँदा पञ्चाङ्गको मिति र स्थान जाँच्नुहोस्। गोचर सूचना सदस्यता र एपभित्रका सूचना हेर्नुहोस्। यो नमुनाले बाहिर सूचना पठाउँदैन।"],
  ["Assistant limits","सहायकका सीमा",
    "Ask about the selected chart or available evidence. The Assistant may decline unsupported questions. It cannot give certain predictions or professional advice.",
    "छानिएको कुण्डली वा उपलब्ध प्रमाणबारे सोध्नुहोस्। आधार नभएका प्रश्नमा सहायकले उत्तर नदिन सक्छ। यसले निश्चित भविष्यवाणी वा व्यावसायिक सल्लाह दिन सक्दैन।"],
  ["Membership plans","सदस्यता योजना",
    "Compare Free and Plus in Membership. Plus adds features such as detailed reports. Professional is unavailable. A demo grant is separate from a purchase.",
    "सदस्यतामा निःशुल्क र प्लस तुलना गर्नुहोस्। प्लसमा विस्तृत प्रतिवेदन जस्ता सुविधा थपिन्छन्। प्रोफेसनल उपलब्ध छैन। नमुना अनुदान खरिदभन्दा फरक हो।"],
  ["Mock payments and renewal","नमुना भुक्तानी र नवीकरण",
    "Apply one eligible code before confirming a Plus order. Check the amount and payment history. Only verified delivery adds 30 days. Renew manually. Receipts are for demonstration only.",
    "प्लस अर्डर पुष्टि गर्नुअघि एउटा मान्य कोड लागू गर्नुहोस्। रकम र भुक्तानी इतिहास जाँच्नुहोस्। प्रमाणित रूपमा सुविधा मिलेपछि मात्र ३० दिन थपिन्छ। आफैँ नवीकरण गर्नुहोस्। रसिद नमुनाका लागि मात्र हो।"],
  ["Practitioners and appointments","ज्योतिषी र भेटघाट",
    "In the separate marketplace demo, Admin reviews credentials and listings separately. Request an available time and check for confirmation. No live consultation takes place.",
    "छुट्टै बजार नमुनामा व्यवस्थापकले प्रमाणपत्र र सूची छुट्टाछुट्टै जाँच गर्छन्। उपलब्ध समय अनुरोध गरी पुष्टि हेर्नुहोस्। वास्तविक परामर्श हुँदैन।"],
  ["Chart-sharing consent","कुण्डली साझा गर्ने सहमति",
    "Booking does not require sharing. If you choose to share a chart, check the limited evidence and withdraw permission from the appointment when needed.",
    "भेटका लागि कुण्डली साझा गर्नु पर्दैन। साझा गर्दा सीमित विवरण जाँच्नुहोस् र आवश्यक परे भेटघाटबाट अनुमति फिर्ता लिनुहोस्।"],
  ["Privacy and deletion","गोपनीयता र खाता मेटाउने तरिका",
    "Export your data from the account controls before permanent deletion. Ticket messages are included and are removed with the account. Never add credentials to a ticket.",
    "खाता स्थायी रूपमा मेटाउनुअघि खाता नियन्त्रणबाट आफ्नो डाटा निर्यात गर्नुहोस्। टिकटका सन्देश निर्यातमा समावेश हुन्छन् र खातासँगै मेटिन्छन्। टिकटमा गोप्य विवरण नराख्नुहोस्।"],
  ["Opening a support ticket","सहायता टिकट खोल्ने तरिका",
    "Choose Support, select a category and describe what happened. Keep the ticket ID. Open a ticket to read replies. A follow-up reopens a resolved ticket. Open a new one after closure.",
    "सहायता रोज्नुहोस्, वर्ग छान्नुहोस् र समस्या लेख्नुहोस्। टिकट नम्बर राख्नुहोस्। जवाफ पढ्न टिकट खोल्नुहोस्। थप सन्देशले समाधान भएको टिकट फेरि खुल्छ। बन्द भएपछि नयाँ टिकट खोल्नुहोस्।"],
];

export function GrowthHelp({locale}:{locale:Locale}) {
  const [search,setSearch]=useState("");
  const i=locale==="ne"?1:0;
  const matches=articles.filter(row=>(row[i]+row[i+2]).toLowerCase().includes(search.trim().toLowerCase()));
  return <article>
    <h2>{i?"सहायता केन्द्र":"Help center"}</h2>
    <p>{i?"ज्योतिष परम्परागत व्याख्याको अभ्यास हो। कुण्डली नतिजा भविष्यवाणी गर्ने भरपर्दो विधि होइन। वास्तविक भुक्तानी र सार्वजनिक व्यापार बन्द छन्।":"Astrology is a traditional interpretive practice. Kundali cannot reliably predict outcomes. Real payments and public commercial operation are disabled."}</p>
    <label htmlFor="help-search">{i?"विषय खोज्नुहोस्":"Search help"}
      <input type="search" name="search" id="help-search" value={search} onChange={e=>setSearch(e.target.value)}/>
    </label>
    {!matches.length && <p role="status">{i?"विषय भेटिएन।":"No matching topics."}</p>}
    {matches.map(row=><details key={row[0]}><summary>{row[i]}</summary><p>{row[i+2]}</p></details>)}
  </article>;
}
