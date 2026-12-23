import { dailyCsv, series } from "./analytics-csv";
import { states, topics } from "./market-data";

export const labels = {
  registered:["Registered accounts","दर्ता भएका खाता"],
  active:["Active","सक्रिय"], deactivated:["Deactivated","निष्क्रिय"],
  free:["Free","निःशुल्क"], plus:["Active Plus","सक्रिय प्लस"],
  purchased:["Purchased Plus","खरिद गरिएको प्लस"], granted:["Granted Plus","प्रदान गरिएको प्लस"],
  expired_memberships:["Expired memberships","म्याद सकिएका सदस्यता"],
  practitioners:["Approved practitioners","स्वीकृत ज्योतिषी"],
  published:["Published listings","प्रकाशित परिचय"], services:["Enabled services","सक्रिय सेवा"],
  available:["Open future slots","उपलब्ध समय"],
  registrations:["Registrations","नयाँ दर्ता"], activity:["Distinct owners","फरक खाताधनी"],
  snapshots:["Saved natal charts","सुरक्षित जन्मकुण्डली"], turns:["Saved Assistant exchanges","सुरक्षित प्रश्नोत्तर"],
  notifications:["Transit alerts created","सिर्जित गोचर सूचना"],
  attempts:["Checkouts","भुक्तानी प्रयास"], converted:["Verified from cohort","प्रयासमध्ये प्रमाणित"],
  verified:["Verified payments","प्रमाणित भुक्तानी"], gross_paisa:["Gross verified · NPR","प्रमाणित कुल · रु."],
  delivered:["Paid periods issued","जारी भएका सशुल्क अवधि"],
  new_periods:["New periods","नयाँ अवधि"], renewals:["Manual extensions","म्यानुअल नवीकरण"],
  endings:["Paid periods ended","सकिएका सशुल्क अवधि"], extended:["Extended in advance","अग्रिम नवीकरण"],
  open_reviews:["Awaiting reconciliation now","हाल मिलान आवश्यक"],
  refund_flags:["Refund review flags now","हाल फिर्ता समीक्षा आवश्यक"],
  refund_requests:["Refund reviews requested","फिर्ता समीक्षा अनुरोध"],
  refund_reports:["Provider refund reports","प्रदायकको फिर्ता रिपोर्ट"],
};
export { series };
export const orderStates = {
  initiated:["Initiated","सुरु"], pending:["Pending","बाँकी"], delivered:["Delivered","जारी"],
  failed:["Failed","असफल"], cancelled:states.cancelled, expired:states.expired,
  review:["Reconciliation","मिलान आवश्यक"], refunded:["Refund reported","फिर्ता रिपोर्ट"],
};
export const bookingStates = {
  requested:states.requested, confirmed:states.confirmed, completed:states.completed,
  declined:states.declined, cancelled:states.cancelled, expired:states.expired,
};
export type Metric = keyof typeof labels;
export type Series = typeof series[number];
type Row = {day:string; requests:number} & Partial<Record<Series,number>>;
type Provider = {provider:"mock"|"esewa"|"khalti"} & Record<keyof typeof orderStates,number>;
type Shared = {
  window:{start:string;end:string;as_of:string;partial:boolean;timezone:"Asia/Kathmandu";synthetic:true};
  daily:Row[];
  appointments:Record<keyof typeof bookingStates | keyof typeof topics | "total" | "ever_confirmed" | "due",number>;
  missing_dates:number;
};
export type Business = Shared & {summary:Record<Metric,number>;providers:Provider[]};
export type Report = Business | (Shared & {upcoming:{starts:string; ends:string}[]});
export const keys = <T extends object>(obj:T) => Object.keys(obj) as Array<keyof T>;

export function exportDaily(data:Business) {
  const csv=dailyCsv(data);
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  const link=document.createElement("a");
  link.href=url;
  link.download="kundali-synthetic-daily.csv";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
