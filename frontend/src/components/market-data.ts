import { COMMON_TIMEZONES } from "@/lib/kundali/constants";

export const topics = {
  kundali: ["General Kundali", "जन्मकुण्डली", "Explore the birth chart, signs and houses.", "जन्मकुण्डलीका राशि र भावबारे छलफल।"],
  milan: ["Kundali Milan", "कुण्डली मिलान", "Discuss traditional compatibility factors and their limits.", "परम्परागत मिलानका आधार र तिनका सीमाबारे छलफल।"],
  career: ["Career and education", "पेसा र शिक्षा", "Reflect on study and work through chart symbolism.", "कुण्डलीका प्रतीकमार्फत अध्ययन र कामबारे मनन।"],
  dasha: ["Dasha and transits", "दशा र गोचर", "Read traditional periods alongside planetary movements.", "ग्रहको गतिसँगै परम्परागत दशाको अध्ययन।"],
};
export const bios = {
  intro: ["I introduce Vedic charts through everyday examples, one placement at a time.", "म दैनिक जीवनका उदाहरणबाट एक पटकमा एउटा ग्रहस्थिति बुझाउँछु।"],
  study: ["I use a structured reading of signs and houses to explain traditional chart methods.", "म राशि र भावको क्रमबद्ध अध्ययनबाट कुण्डली हेर्ने परम्परागत विधि बुझाउँछु।"],
  dialogue: ["I start with your questions and discuss how different traditions interpret the same chart.", "म तपाईंका प्रश्नबाट सुरु गरी एउटै कुण्डलीलाई विभिन्न परम्पराले कसरी बुझ्छन् भन्नेबारे छलफल गर्छु।"],
};
export const languages = { both: ["Nepali and English","नेपाली र अङ्ग्रेजी"], ne: ["Nepali","नेपाली"], en: ["English","अङ्ग्रेजी"] };
export const states = {
  draft:["Draft","मस्यौदा"], pending:["Awaiting review","समीक्षाको प्रतीक्षामा"], approved:["Published","प्रकाशित"],
  rejected:["Rejected","अस्वीकृत"], unpublished:["Unpublished","प्रकाशन रोकिएको"],
  requested:["Requested","अनुरोध गरिएको"], confirmed:["Confirmed","पुष्टि भएको"], cancelled:["Cancelled","रद्द भएको"],
  declined:["Declined","अस्वीकृत"], completed:["Completed","सम्पन्न"], expired:["Expired","म्याद सकिएको"],
};
export const reasons: Record<string,string[]> = {
  request:["Booking request","समय अनुरोध"], moderation:["Admin cancellation","प्रशासकबाट रद्द"],
  consent:["Sharing allowed","साझेदारीको अनुमति"], revoke:["Consent withdrawn","सहमति फिर्ता"],
  view:["Chart viewed","कुण्डली हेरिएको"], profile:["Listing saved","विवरण सुरक्षित"],
  open:["Slot opened","समय थपिएको"], withdraw:["Slot withdrawn","समय हटाइएको"],
  timeout:["Request expired","अनुरोधको म्याद सकिएको"], service:["Service saved","सेवा सुरक्षित"],
  suspension:["Suspension","निलम्बन"], deactivation:["Account disabled","खाता निष्क्रिय"], erasure:["Account deleted","खाता हटाइएको"],
};
export type Service = {id:string; topic:keyof typeof topics; minutes:number; paisa:number; enabled:boolean};
export type Slot = {id:string; service:string; bs:string|null; starts:string; ends:string};
export type Listing = {
  name:string; practitioner:string; revision:string; state:keyof typeof states; eligible:boolean;
  bio:keyof typeof bios; languages:keyof typeof languages; image:string|null; photo:boolean;
  services:Service[]; slots:Slot[];
};
export type Booking = Pick<Service,"id"|"topic"|"minutes"|"paisa"> & Pick<Slot,"starts"|"ends"|"bs"> & {
  name:string; practitioner:string; state:keyof typeof states; shared:boolean; expires:string; mine:boolean;
};
export type Data = {
  listings:Listing[]; bookings:Booking[]; charts:{id:string;created_at:string}[]; now:string;
  events:{created_at:string;target_id:string|null;actor_id:string|null;metadata:{reason:string;before:keyof typeof states;after:keyof typeof states}}[];
  notices:{appointment:string;created:string;state:keyof typeof states}[];
};
export type Evidence = {certainty:string;placements:{planet:string;sign:string;house:number}[]};
export const zones = COMMON_TIMEZONES;
