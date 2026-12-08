"use client";

import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import type { Locale } from "@/lib/kundali/types";

export function OperationalHeader({
  locale,
  setLocale,
  languageLabel,
  roleLabel,
  account,
}: {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  languageLabel: string;
  roleLabel: string;
  account: ReactNode;
}) {
  const nepali = locale === "ne";

  return (
    <header className="role-header">
      <div className="role-header-inner">
        <div className="role-identity">
          <Link href="/" className="role-brand">
            <Image
              src={nepali ? "/brand/logo-ne-dark.svg" : "/brand/logo-en-dark.svg"}
              alt={nepali ? "कुण्डली · Kundali" : "Kundali · कुण्डली"}
              width={nepali ? 145 : 197}
              height={64}
              unoptimized
            />
          </Link>
          <span className="role-label">{roleLabel}</span>
        </div>
        <div className="role-header-actions">
          <div role="group" aria-label={languageLabel} className="role-languages">
            {(["en", "ne"] as const).map((language) => (
              <button key={language} type="button" lang={language} aria-pressed={locale === language} onClick={() => setLocale(language)}>
                {language === "en" ? "EN" : "नेपाली"}
              </button>
            ))}
          </div>
          {account}
        </div>
      </div>
    </header>
  );
}
