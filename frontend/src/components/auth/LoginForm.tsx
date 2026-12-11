"use client";

import Link from "next/link";
import React, { useEffect, useEffectEvent, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { AuthPanelLayout } from "@/components/auth/AuthPanelLayout";
import { AuthPasswordInput } from "./AuthPasswordInput";
import { AuthWorkspaceChoice } from "./AuthWorkspaceChoice";
import { getApplicationStanding } from "@/lib/api/astrologer";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import {
  authIntentHref, needsProfessionalStanding, resolveWorkspaceDestination, validateLoginInputs,
  type WorkspaceIntent,
} from "@/lib/auth/navigation";
import {
  resolveLocalizedAuthErrors,
  type AuthLocale,
  type AuthMessages,
} from "@/lib/auth/ui-helpers";

export interface LoginFormProps {
  messagesByLocale: Record<AuthLocale, AuthMessages>;
  initialLocale?: AuthLocale;
  initialIntent?: WorkspaceIntent | null;
  redirectParam?: string | null;
  registeredParam?: string | null;
  onNavigate?: (href: string) => void;
}

export function LoginForm({
  messagesByLocale,
  initialLocale = "en",
  initialIntent = null,
  redirectParam = null,
  registeredParam = null,
  onNavigate,
}: LoginFormProps) {
  const session = useAuthSession();
  const [locale, setLocale] = useState<AuthLocale>(initialLocale);
  const [intent, setIntent] = useState<WorkspaceIntent | null>(initialIntent);
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isRetryingSession, setIsRetryingSession] = useState<boolean>(false);
  const [errorMessages, setErrorMessages] = useState<string[]>([]);
  const [validationFieldError, setValidationFieldError] = useState<
    "emailInvalid" | "passwordRequired" | null
  >(null);

  const submitLockRef = useRef<boolean>(false);
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const t = messagesByLocale[locale];
  const userId = session.user?.id;
  const role = session.user?.role;
  const navigate = useEffectEvent(async (id: string, verifiedRole: string, signal: AbortSignal) => {
    let approved = false;
    if (needsProfessionalStanding(verifiedRole, intent, redirectParam)) {
      const config = createScopedAuthConfig(session, id, signal);
      approved = (await getApplicationStanding(config, signal).catch(() => null)) === "approved";
    }
    const latest = session.getSnapshot();
    if (!signal.aborted && latest.isAuthenticated && latest.user?.id === id && latest.user.role === verifiedRole) {
      onNavigate?.(resolveWorkspaceDestination({
        role: verifiedRole, approved, intent, rawRedirect: redirectParam, locale,
      }));
    }
  });

  useEffect(() => {
    if (session.status !== "authenticated" || !onNavigate || !userId || !role) return;
    const request = new AbortController();
    void navigate(userId, role, request.signal);
    return () => request.abort();
  }, [onNavigate, userId, role, session.status, intent, redirectParam, locale]);

  useEffect(() => {
    if (errorMessages.length) errorSummaryRef.current?.focus();
  }, [errorMessages]);

  async function handleRetrySession() {
    if (isRetryingSession || isSubmitting) {
      return;
    }
    setIsRetryingSession(true);
    setErrorMessages([]);
    try {
      const next = await session.retrySession();
      if (next.status === "authenticated") {
        setPassword("");
      } else if (next.status === "unavailable") {
        setErrorMessages([t.errorSessionRecovery]);
      }
    } finally {
      setIsRetryingSession(false);
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting || submitLockRef.current || session.status === "checking") {
      return;
    }

    const validation = validateLoginInputs(email, password);
    if (validation.errorKey) {
      setValidationFieldError(validation.errorKey);
      setErrorMessages([]);
      event.currentTarget.querySelector<HTMLInputElement>(
        validation.errorKey === "emailInvalid" ? "#login-email" : "#login-password",
      )?.focus();
      return;
    }

    setValidationFieldError(null);
    setErrorMessages([]);
    submitLockRef.current = true;
    setIsSubmitting(true);

    try {
      const result = await session.login(validation.email, password);
      if (result.ok) {
        setPassword("");
        return;
      }
      if (result.code === "SESSION_RECOVERY_UNAVAILABLE") {
        // The unavailable session box renders errorSessionRecovery with Retry session.
        return;
      }
      setErrorMessages(resolveLocalizedAuthErrors(result, t));
    } finally {
      submitLockRef.current = false;
      setIsSubmitting(false);
    }
  }

  const displayedErrors = validationFieldError
    ? [
        validationFieldError === "emailInvalid"
          ? t.validationEmailInvalid
          : t.validationPasswordRequired,
      ]
    : errorMessages;

  const isChecking = session.status === "checking" || (session.status === "authenticated" && Boolean(onNavigate));
  const isUnavailable = session.status === "unavailable";
  const isFormBusy = isSubmitting || isRetryingSession;

  return (
    <AuthPanelLayout
      locale={locale}
      onLocaleChange={setLocale}
      messages={t}
      title={t.loginTitle}
      subtitle={t.loginSubtitle}
      workspace={null}
    >
      {isChecking ? (
        <div
          role="status"
          className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-4 py-3 text-xs"
        >
          <p className="font-semibold text-[var(--kundali-navy)]">{t.checkingSessionTitle}</p>
          <p className="mt-1 leading-relaxed text-[var(--kundali-muted)]">
            {t.checkingSessionBody}
          </p>
        </div>
      ) : null}

      {!isChecking && isUnavailable ? (
        <div
          role="alert"
          className="mb-4 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-4 py-3 text-xs"
        >
          <p className="font-semibold text-[var(--kundali-crimson)]">{t.unavailableTitle}</p>
          <p className="mt-1 leading-relaxed text-[var(--kundali-ink)]">
            {session.hasRecoverableSession ? t.errorSessionRecovery : t.unavailableBody}
          </p>
          <button
            type="button"
            disabled={isFormBusy}
            onClick={() => void handleRetrySession()}
            className="mt-3 inline-flex min-h-[40px] items-center rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-surface)] px-3.5 py-2 text-xs font-semibold text-[var(--kundali-crimson)] hover:bg-[var(--kundali-cream)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isRetryingSession ? t.retryingSessionButton : t.retrySessionButton}
          </button>
        </div>
      ) : null}

      {!isChecking && registeredParam === "1" && displayedErrors.length === 0 ? (
        <div
          role="status"
          className="mb-4 rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-3.5 py-2.5 text-xs font-medium text-[var(--kundali-emerald)]"
        >
          {t.registeredBanner}
        </div>
      ) : null}

      {!isChecking ? (
        <form onSubmit={handleSubmit} className="auth-form" noValidate aria-busy={isFormBusy}>
          <AuthWorkspaceChoice intent={intent} onChange={setIntent} messages={t} disabled={isFormBusy} />
          {displayedErrors.length > 0 ? (
            <div
              id="login-form-error"
              ref={errorSummaryRef}
              role="alert"
              tabIndex={-1}
              className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-3.5 py-2.5 font-medium text-[var(--kundali-crimson)]"
            >
              {displayedErrors.length === 1 ? (
                <p>{displayedErrors[0]}</p>
              ) : (
                <ul className="list-disc space-y-1 pl-4">
                  {displayedErrors.map((msg) => (
                    <li key={msg}>{msg}</li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}

          <div>
            <label htmlFor="login-email" className="block font-semibold text-[var(--kundali-ink)]">
              {t.loginEmailLabel}
            </label>
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="username"
              required
              disabled={isFormBusy}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t.loginEmailPlaceholder}
              aria-invalid={validationFieldError === "emailInvalid" ? "true" : undefined}
              aria-describedby={validationFieldError === "emailInvalid" ? "login-form-error" : undefined}
              className="kundali-field mt-1.5 min-h-[44px] w-full rounded border bg-[var(--kundali-surface)] px-3 py-2 text-sm text-[var(--kundali-ink)] disabled:cursor-not-allowed disabled:bg-[var(--kundali-strip)]"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block font-semibold text-[var(--kundali-ink)]"
            >
              {t.loginPasswordLabel}
            </label>
            <AuthPasswordInput
              id="login-password"
              name="password"
              messages={t}
              fieldLabel={t.loginPasswordLabel}
              autoComplete="current-password"
              required
              disabled={isFormBusy}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.loginPasswordPlaceholder}
              aria-invalid={validationFieldError === "passwordRequired" ? "true" : undefined}
              aria-describedby={validationFieldError === "passwordRequired" ? "login-form-error" : undefined}
              className="kundali-field mt-1.5 min-h-[44px] w-full rounded border bg-[var(--kundali-surface)] px-3 py-2 text-sm text-[var(--kundali-ink)] disabled:cursor-not-allowed disabled:bg-[var(--kundali-strip)]"
            />
          </div>

          <Link
            href={locale === "ne" ? "/auth/forgot-password?lang=ne" : "/auth/forgot-password"}
            prefetch={false}
            className="auth-recovery-link inline-flex min-h-11 items-center font-semibold text-[var(--kundali-navy)] underline underline-offset-4"
          >
            {t.forgotPasswordLink}
          </Link>

          <button
            type="submit"
            disabled={isFormBusy}
            className="inline-flex min-h-[44px] w-full items-center justify-center rounded bg-[var(--kundali-navy)] px-4 py-2.5 text-sm font-semibold text-[var(--kundali-cream)] hover:bg-[var(--kundali-navy-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? t.loginSubmitting : t.loginSubmit}
          </button>

          <p className="auth-form-footer">
            {t.noAccountPrompt}{" "}
            <Link
            href={authIntentHref("/register", intent, locale)}
              className="font-semibold text-[var(--kundali-navy)] underline decoration-[var(--kundali-border)] underline-offset-2 hover:text-[var(--kundali-emerald)]"
            >
              {t.createAccountLink}
            </Link>
          </p>
        </form>
      ) : null}
    </AuthPanelLayout>
  );
}
