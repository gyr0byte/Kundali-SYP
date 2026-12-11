"use client";

import { AccountHeader } from "./AccountHeader";
import React from "react";
import type { AuthLocale, AuthMessages } from "@/lib/auth/ui-helpers";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";

interface AuthPanelLayoutProps {
  locale: AuthLocale;
  onLocaleChange: (next: AuthLocale) => void;
  messages: AuthMessages;
  title: string;
  subtitle: string;
  workspace?: { href: string; label: string } | null;
  children: React.ReactNode;
}

export function AuthPanelLayout({
  locale,
  onLocaleChange,
  messages,
  title,
  subtitle,
  workspace = { href: "/user", label: messages.backToWorkspace },
  children,
}: AuthPanelLayoutProps) {
  useDocumentLanguage(locale);
  return (
    <div
      lang={locale}
      data-heritage-surface="light"
      className="account-surface account-auth-surface flex min-h-screen flex-col"
    >
      <a
        href="#auth-form-panel"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-[var(--kundali-navy)] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-[var(--kundali-cream)]"
      >
        {messages.skipToForm}
      </a>

      <AccountHeader
        locale={locale}
        workspace={workspace ?? undefined}
        language={{ label: messages.localeLabel, onChange: onLocaleChange }}
      />

      <main className="account-auth-main">
        <section
          id="auth-form-panel"
          tabIndex={-1}
          aria-labelledby="auth-panel-heading"
          className="account-auth-panel"
        >
          <div className="account-auth-intro">
            <h1 id="auth-panel-heading" className="account-title">{title}</h1>
            <p>{subtitle}</p>
          </div>

          <div className="account-auth-body">{children}</div>
        </section>
      </main>
    </div>
  );
}
