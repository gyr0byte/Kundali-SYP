"use client";

import { useEffect, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { ApiClientError, resolveApiBaseUrl } from "@/lib/api/client";
import {
  changeAcademicRelease, loadAcademicRelease, type AcademicAction,
  type AcademicRelease as Release, type ContributionSummary,
} from "@/lib/api/contributions";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { button, heading } from "./ContributionForms";

const copy = {
  en: {
    title: "Local academic publication",
    scope: "Synthetic passages and fictional approvals only. Restricted to this local academic demo in Nepal.",
    attribution: "Public attribution", loading: "Checking the publication status…", retry: "Reload publication status",
    error: "Could not confirm this action. Reload the status before trying again.",
    unavailable: "This revision does not meet the current publication checks.",
    permission_required: "Waiting for the contributor’s publication permission.",
    authorization_required: "Waiting for a different administrator to authorize this exact revision.",
    ready: "The authorizing administrator can publish the exact revision.",
    published: "Published for local Assistant retrieval and citation.", retired: "Retired from the local corpus.",
    grant: "Grant synthetic publication permission", revoke: "Revoke publication permission",
    authorize: "Record independent synthetic authorization", publish: "Publish for local demonstration", withdraw: "Withdraw local release",
    synthetic: "I confirm this is a synthetic academic record.",
    ownerRights: "I grant reproduction, redistribution and adaptation of this exact revision with the displayed attribution, within this demo.",
    editorRights: "I checked the revision, attribution, rights and restricted scope independently of the accepting editor.",
    explanation: "I approve the exact passage for the stated explanation purpose and checked its applicability.",
  },
  ne: {
    title: "स्थानीय शैक्षिक प्रकाशन",
    scope: "कृत्रिम अंश र काल्पनिक स्वीकृति मात्र। नेपालमा यो स्थानीय शैक्षिक प्रदर्शनका लागि सीमित।",
    attribution: "सार्वजनिक श्रेय", loading: "प्रकाशन स्थिति जाँच गर्दै…", retry: "प्रकाशन स्थिति फेरि हेर्नुहोस्",
    error: "यो काम पुष्टि भएन। फेरि प्रयास गर्नुअघि स्थिति हेर्नुहोस्।",
    unavailable: "यो संस्करणले हालको प्रकाशन जाँच पूरा गर्दैन।",
    permission_required: "योगदानकर्ताको प्रकाशन अनुमति पर्खिरहेको छ।",
    authorization_required: "यही संस्करणका लागि फरक प्रशासकको अनुमति पर्खिरहेको छ।",
    ready: "अनुमति दिने प्रशासकले यही संस्करण प्रकाशित गर्न सक्नुहुन्छ।",
    published: "स्थानीय सहायकले खोज्न र उद्धृत गर्न सक्ने गरी प्रकाशित।", retired: "स्थानीय ज्ञानसङ्ग्रहबाट हटाइयो।",
    grant: "कृत्रिम प्रकाशनको अनुमति दिनुहोस्", revoke: "प्रकाशन अनुमति फिर्ता लिनुहोस्",
    authorize: "स्वतन्त्र कृत्रिम स्वीकृति दर्ता गर्नुहोस्", publish: "स्थानीय प्रदर्शनका लागि प्रकाशित गर्नुहोस्", withdraw: "स्थानीय प्रकाशन फिर्ता लिनुहोस्",
    synthetic: "यो कृत्रिम शैक्षिक अभिलेख हो भनी पुष्टि गर्छु।",
    ownerRights: "यो प्रदर्शनभित्र देखाइएको श्रेयसहित यही संस्करणको प्रतिलिपि, वितरण र रूपान्तरणको अनुमति दिन्छु।",
    editorRights: "स्वीकार गर्ने सम्पादकबाट स्वतन्त्र रूपमा संस्करण, श्रेय, अधिकार र सीमित दायरा जाँचेको छु।",
    explanation: "मैले यही अंशलाई तोकिएको व्याख्याका लागि स्वीकृत गरेको छु र यसको लागू हुने अवस्था जाँचेको छु।",
  },
};

function loopback(value: string) {
  return ["127.0.0.1", "localhost", "[::1]"].includes(new URL(value).hostname);
}

export function AcademicRelease({ entry, actorId, locale, editor, digest }: {
  entry: ContributionSummary; actorId: string; locale: Locale; editor: boolean; digest: string;
}) {
  const auth = useAuthSession();
  const [result, setResult] = useState<Release | null>(null);
  const [feedback, setFeedback] = useState<"idle" | "working" | "error">("idle");
  const [reload, setReload] = useState(0);
  const [action, setAction] = useState<AcademicAction | null>(null);
  const [active, setActive] = useState<AbortController | null>(null);
  const t = copy[locale];

  useEffect(() => {
    if (!loopback(window.location.origin) || !loopback(resolveApiBaseUrl())) return;
    const controller = new AbortController();
    const { signal } = controller;
    const config = createScopedAuthConfig(auth, actorId, signal);
    void loadAcademicRelease({ config, signal }, entry, editor).then(value => {
      if (!signal.aborted) { setResult(value); setFeedback("idle"); }
    }).catch((error: unknown) => {
      if (!signal.aborted && !(error instanceof ApiClientError && error.status === 404)) setFeedback("error");
    });
    return () => controller.abort();
  }, [entry, editor, actorId, auth, reload]);

  useEffect(() => () => active?.abort(), [active]);
  if (!result && feedback !== "error") return null;
  const rights = action === "grant" || action === "authorize";
  const explanation = action === "authorize";
  return <section className="grid gap-2 rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] p-3 text-sm">
    <h3 className={heading}>{t.title}</h3>
    <p>{t.scope}</p>
    <p role="status" className="font-semibold">{feedback === "working" ? t.loading : result && t[result.state]}</p>
    {result?.attribution && <p>{t.attribution} · {result.attribution}</p>}
    {result?.citation_id && <p className="break-all">{result.citation_id}</p>}
    {feedback === "error" && <div className="flex flex-wrap items-center gap-2">
      <p role="alert">{t.error}</p><button type="button" className={button} onClick={() => setReload(value => value + 1)}>{t.retry}</button>
    </div>}
    <div className="flex flex-wrap gap-2">{result?.actions.map(value => <button key={value} type="button" className={button}
      disabled={feedback !== "idle"} aria-expanded={action === value} onClick={() => setAction(current => current === value ? null : value)}>{t[value]}</button>)}</div>
    {action && result && <form key={action} className="grid gap-2" onSubmit={event => {
      event.preventDefault();
      if (active) return;
      const controller = new AbortController();
      const { signal } = controller;
      const fields = new FormData(event.currentTarget);
      if (!fields.has("synthetic") || (rights && !fields.has("rights")) || (explanation && !fields.has("explanation"))) return;
      setActive(controller);
      setFeedback("working");
      void changeAcademicRelease({ config: createScopedAuthConfig(auth, actorId, signal), signal }, entry,
        editor, action, result.digest ?? digest, rights, explanation).then(value => {
        if (!signal.aborted) { setResult(value); setFeedback("idle"); }
      }).catch(() => { if (!signal.aborted) setFeedback("error"); }).finally(() => {
        if (!signal.aborted) { setAction(null); setActive(null); }
      });
    }}>
      <label className="flex min-h-11 items-center gap-2"><input type="checkbox" required name="synthetic" />{t.synthetic}</label>
      {rights && <label className="flex min-h-11 items-center gap-2"><input type="checkbox" required name="rights" />{editor ? t.editorRights : t.ownerRights}</label>}
      {explanation && <label className="flex min-h-11 items-center gap-2"><input type="checkbox" required name="explanation" />{t.explanation}</label>}
      <button type="submit" className={`${button} justify-self-start`} disabled={feedback !== "idle"}>{t[action]}</button>
    </form>}
  </section>;
}
