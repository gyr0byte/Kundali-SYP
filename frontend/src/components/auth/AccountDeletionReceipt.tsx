"use client";

import Link from "next/link";
import en from "@/i18n/privacy.en.json";
import ne from "@/i18n/privacy.ne.json";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import type { Locale } from "@/lib/kundali/types";

export function AccountDeletionReceipt({ locale, confirmed }: { locale: Locale; confirmed: boolean }) {
  useDocumentLanguage(locale);
  const t = locale === "ne" ? ne : en;
  return <main lang={locale} className="mx-auto w-full max-w-2xl px-4 py-12 sm:px-6">
    <div className="space-y-4 rounded border border-[var(--kundali-border)] bg-white p-5 sm:p-8">
      <h1 className="text-2xl font-semibold text-[var(--kundali-navy)]">{confirmed ? t.deletedTitle : t.noReceiptTitle}</h1>
      <p className="text-sm leading-relaxed text-[var(--kundali-muted)]">{confirmed ? t.deletedBody : t.noReceiptBody}</p>
      <Link href={locale === "ne" ? "/?lang=ne" : "/"} className="inline-flex min-h-11 items-center rounded border border-[var(--kundali-navy)] bg-[var(--kundali-navy)] px-3 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)]">{t.home}</Link>
    </div>
  </main>;
}
