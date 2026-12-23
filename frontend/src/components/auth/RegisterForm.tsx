"use client";

import Link from "next/link";
import React, { useEffect, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { AuthPanelLayout } from "@/components/auth/AuthPanelLayout";
import { AuthPasswordInput } from "./AuthPasswordInput";
import { AuthWorkspaceChoice } from "./AuthWorkspaceChoice";
import {
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  authIntentHref,
  validateRegistrationInputs,
  type RegisterValidationErrorKey,
  type WorkspaceIntent,
} from "@/lib/auth/navigation";
import {
  resolveLocalizedAuthErrors,
  type AuthLocale,
  type AuthMessages,
} from "@/lib/auth/ui-helpers";

export interface RegisterFormProps {
  messagesByLocale: Record<AuthLocale, AuthMessages>;
  initialLocale?: AuthLocale;
  initialIntent?: WorkspaceIntent;
  onNavigate?: (href: string) => void;
}

export function RegisterForm({
  messagesByLocale,
  initialLocale = "en",
  initialIntent = "personal",
  onNavigate,
}: RegisterFormProps) {
  const session = useAuthSession();
  const [locale, setLocale] = useState<AuthLocale>(initialLocale);
  const [intent, setIntent] = useState<WorkspaceIntent>(initialIntent);
  const [referral, setReferral] = useState("");
  const demo = process.env.NEXT_PUBLIC_GROWTH_DEMO === "true";
  useEffect(() => {
    if (!demo) return;
    const code = new URLSearchParams(location.hash.slice(1)).get("ref");
    if (code && /^[a-zA-Z0-9_-]{32}$/.test(code)) {
      const timer = setTimeout(() => setReferral(code), 0);
      return () => clearTimeout(timer);
    }
  }, [demo]);
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [confirmPassword, setConfirmPassword] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isRetryingSession, setIsRetryingSession] = useState<boolean>(false);
  const [registrationComplete, setRegistrationComplete] = useState<boolean>(false);
  const [errorMessages, setErrorMessages] = useState<string[]>([]);
  const [validationFieldError, setValidationFieldError] =
    useState<RegisterValidationErrorKey | null>(null);

  const submitLockRef = useRef<boolean>(false);
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const t = messagesByLocale[locale];
  const signIn = authIntentHref("/login", intent, locale);

  useEffect(() => {
    if (session.status === "authenticated") onNavigate?.(signIn);
  }, [onNavigate, session.status, signIn]);

  useEffect(() => {
    if (errorMessages.length) errorSummaryRef.current?.focus();
  }, [errorMessages]);

  async function handleRetrySession() {
    if (isRetryingSession || isSubmitting) {
      return;
    }
    setIsRetryingSession(true);
    try {
      await session.retrySession();
    } finally {
      setIsRetryingSession(false);
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting || submitLockRef.current || session.status === "checking") {
      return;
    }

    const validation = validateRegistrationInputs(email, password, confirmPassword);
    if (validation.errorKey) {
      setValidationFieldError(validation.errorKey);
      setErrorMessages([]);
      const field = validation.errorKey === "emailInvalid" ? "email"
        : validation.errorKey === "passwordMismatch" ? "confirm-password" : "password";
      event.currentTarget.querySelector<HTMLInputElement>(`#register-${field}`)?.focus();
      return;
    }

    setValidationFieldError(null);
    setErrorMessages([]);
    setRegistrationComplete(false);
    submitLockRef.current = true;
    setIsSubmitting(true);

    try {
      const result = await session.register(validation.email, password, referral.trim() || undefined);
      if (result.ok) {
        setPassword("");
        setConfirmPassword("");
        setRegistrationComplete(true);
        onNavigate?.(authIntentHref("/login", intent, locale, true));
        return;
      }
      setErrorMessages(resolveLocalizedAuthErrors(result, t));
    } finally {
      submitLockRef.current = false;
      setIsSubmitting(false);
    }
  }

  function resolveClientValidationMessage(key: RegisterValidationErrorKey): string {
    switch (key) {
      case "emailInvalid":
        return t.validationEmailInvalid;
      case "passwordTooShort":
        return t.validationPasswordTooShort;
      case "passwordTooLong":
        return t.validationPasswordTooLong;
      case "passwordMismatch":
        return t.validationPasswordMismatch;
    }
  }

  const displayedErrors = validationFieldError
    ? [resolveClientValidationMessage(validationFieldError)]
    : errorMessages;

  const isChecking = session.status === "checking" || (session.status === "authenticated" && Boolean(onNavigate));
  const isUnavailable = session.status === "unavailable";
  const isFormBusy = isSubmitting || isRetryingSession;

  return (
    <AuthPanelLayout
      locale={locale}
      onLocaleChange={setLocale}
      messages={t}
      title={t.registerTitle}
      subtitle={t.registerSubtitle}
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
          <p className="mt-1 leading-relaxed text-[var(--kundali-ink)]">{t.unavailableBody}</p>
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

      {!isChecking && registrationComplete ? (
        <div
          role="status"
          className="mb-4 rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-3.5 py-2.5 text-xs font-medium text-[var(--kundali-emerald)]"
        >
          {t.registerSuccessNotice}
        </div>
      ) : null}

      {!isChecking ? (
        <form onSubmit={handleSubmit} className="auth-form" noValidate aria-busy={isFormBusy}>
          <AuthWorkspaceChoice intent={intent} onChange={setIntent} messages={t} registering disabled={isFormBusy} />
          {displayedErrors.length > 0 ? (
            <div
              id="register-form-error"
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
            <label
              htmlFor="register-email"
              className="block font-semibold text-[var(--kundali-ink)]"
            >
              {t.registerEmailLabel}
            </label>
            <input
              id="register-email"
              name="email"
              type="email"
              autoComplete="username"
              required
              disabled={isFormBusy}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t.registerEmailPlaceholder}
              aria-invalid={validationFieldError === "emailInvalid" ? "true" : undefined}
              aria-describedby={validationFieldError === "emailInvalid" ? "register-form-error" : undefined}
              className="kundali-field mt-1.5 min-h-[44px] w-full rounded border bg-[var(--kundali-surface)] px-3 py-2 text-sm text-[var(--kundali-ink)] disabled:cursor-not-allowed disabled:bg-[var(--kundali-strip)]"
            />
          </div>

          <div>
            <label
              htmlFor="register-password"
              className="block font-semibold text-[var(--kundali-ink)]"
            >
              {t.registerPasswordLabel}
            </label>
            <AuthPasswordInput
              id="register-password"
              name="password"
              messages={t}
              fieldLabel={t.registerPasswordLabel}
              autoComplete="new-password"
              required
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              disabled={isFormBusy}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.registerPasswordPlaceholder}
              aria-invalid={
                validationFieldError === "passwordTooShort" ||
                validationFieldError === "passwordTooLong"
                  ? "true"
                  : undefined
              }
              aria-describedby={
                validationFieldError === "passwordTooShort" || validationFieldError === "passwordTooLong"
                  ? "register-password-rules register-form-error"
                  : "register-password-rules"
              }
              className="kundali-field mt-1.5 min-h-[44px] w-full rounded border bg-[var(--kundali-surface)] px-3 py-2 text-sm text-[var(--kundali-ink)] disabled:cursor-not-allowed disabled:bg-[var(--kundali-strip)]"
            />
            <p
              id="register-password-rules"
              className="account-password-rules"
            >
              {t.passwordRulesSummary}
            </p>
          </div>

          <div>
            <label
              htmlFor="register-confirm-password"
              className="block font-semibold text-[var(--kundali-ink)]"
            >
              {t.registerConfirmPasswordLabel}
            </label>
            <AuthPasswordInput
              id="register-confirm-password"
              name="confirmPassword"
              messages={t}
              fieldLabel={t.registerConfirmPasswordLabel}
              autoComplete="new-password"
              required
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              disabled={isFormBusy}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder={t.registerConfirmPasswordPlaceholder}
              aria-invalid={validationFieldError === "passwordMismatch" ? "true" : undefined}
              aria-describedby={validationFieldError === "passwordMismatch" ? "register-form-error" : undefined}
              className="kundali-field mt-1.5 min-h-[44px] w-full rounded border bg-[var(--kundali-surface)] px-3 py-2 text-sm text-[var(--kundali-ink)] disabled:cursor-not-allowed disabled:bg-[var(--kundali-strip)]"
            />
          </div>

          {demo && <label htmlFor="referral">
            {locale === "ne" ? "नमुना निमन्त्रणा कोड (ऐच्छिक)" : "Demo referral code (optional)"}
            <input id="referral" name="referral" className="kundali-field mt-1.5 min-h-11 w-full rounded border px-3" value={referral}
              onChange={e=>setReferral(e.target.value)} maxLength={32} autoComplete="off" disabled={isFormBusy}/>
            <small>{locale === "ne" ? "मान्य कोडले निमन्त्रणा दर्ता गर्छ। कुनै पुरस्कार छैन।" : "Valid codes record a referral. No rewards."}</small>
          </label>}
          <button
            type="submit"
            disabled={isFormBusy}
            className="inline-flex min-h-[44px] w-full items-center justify-center rounded bg-[var(--kundali-navy)] px-4 py-2.5 text-sm font-semibold text-[var(--kundali-cream)] hover:bg-[var(--kundali-navy-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? t.registerSubmitting : t.registerSubmit}
          </button>

          <p className="auth-form-footer">
            {t.alreadyHaveAccountPrompt}{" "}
            <Link
              href={signIn}
              className="font-semibold text-[var(--kundali-navy)] underline decoration-[var(--kundali-border)] underline-offset-2 hover:text-[var(--kundali-emerald)]"
            >
              {t.signInLink}
            </Link>
          </p>
        </form>
      ) : null}
    </AuthPanelLayout>
  );
}
