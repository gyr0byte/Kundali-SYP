"use client";

import Link from "next/link";
import { AccountHeader } from "./AccountHeader";
import en from "@/i18n/privacy.en.json";
import ne from "@/i18n/privacy.ne.json";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import type { Locale } from "@/lib/kundali/types";

export function AccountDeletionReceipt({ locale, confirmed }: { locale: Locale; confirmed: boolean }) {
  useDocumentLanguage(locale);
  const t = locale === "ne" ? ne : en;
  return (
    <div lang={locale} data-heritage-surface="light" className="account-surface min-h-screen">
      <AccountHeader locale={locale} />
      <main className="account-receipt-main">
        <section aria-labelledby="receipt-heading" className="account-sheet account-receipt">
          <h1 id="receipt-heading" className="account-title">{confirmed ? t.deletedTitle : t.noReceiptTitle}</h1>
          <p>{confirmed ? t.deletedBody : t.noReceiptBody}</p>
          <Link href={locale === "ne" ? "/?lang=ne" : "/"} className="account-action">{t.home}</Link>
        </section>
      </main>
    </div>
  );
}
