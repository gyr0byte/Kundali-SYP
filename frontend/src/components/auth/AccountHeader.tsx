import Image from "next/image";
import Link from "next/link";
import type { Locale } from "@/lib/kundali/types";

interface AccountHeaderProps {
  locale: Locale;
  workspace?: { href: string; label: string };
  language?: { label: string; onChange: (next: Locale) => void };
}

export function AccountHeader({ locale, workspace, language }: AccountHeaderProps) {
  const nepali = locale === "ne";

  return (
    <header className="account-header">
      <div className="account-header-inner">
        <Link href={nepali ? "/?lang=ne" : "/"} className="account-wordmark">
          <Image
            src={nepali ? "/brand/logo-ne-light.svg" : "/brand/logo-en-light.svg"}
            alt={nepali ? "कुण्डली · Kundali" : "Kundali · कुण्डली"}
            width={nepali ? 145 : 197}
            height={64}
            unoptimized
          />
        </Link>
        {workspace || language ? (
          <div className="account-header-actions">
            {workspace ? <Link href={workspace.href} className="account-workspace-link">{workspace.label}</Link> : null}
            {language ? (
              <div className="account-languages kundali-segments" role="group" aria-label={language.label}>
                {(["en", "ne"] as const).map((next) => (
                  <button key={next} type="button" lang={next} aria-pressed={locale === next} onClick={() => language.onChange(next)}>
                    {next === "en" ? "EN" : "नेपाली"}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </header>
  );
}
