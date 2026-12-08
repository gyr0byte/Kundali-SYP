"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AuthPanelLayout } from "./AuthPanelLayout";
import { useAuthSession } from "./AuthSessionProvider";
import { validateNewPassword, validateRecoveryEmail } from "@/lib/auth/navigation";
import type { AuthMutationResult } from "@/lib/auth/session-client";
import { resolveLocalizedAuthErrors, type AuthLocale } from "@/lib/auth/ui-helpers";
import en from "@/i18n/en.json";
import ne from "@/i18n/ne.json";
import passwordEn from "@/i18n/password.en.json";
import passwordNe from "@/i18n/password.ne.json";

type Mode = "forgot" | "reset" | "change";
type MessageKey = keyof typeof passwordEn | keyof typeof en.auth;
type Feedback = { key: MessageKey; kind: "success" | "error"; terminal?: boolean; rateLimit?: AuthMutationResult; focusField?: string };

const messages = { en: { auth: en.auth, password: passwordEn }, ne: { auth: ne.auth, password: passwordNe } };
const fieldClasses = "kundali-field mt-1.5 w-full rounded border px-3 py-2 text-[var(--kundali-ink)]";
const linkClasses = "inline-flex min-h-11 items-center font-semibold text-[var(--kundali-navy)] underline underline-offset-4";

export function PasswordManagement({ mode }: { mode: Mode }) {
  const auth = useAuthSession();
  const searchParams = useSearchParams();
  const [language, setLanguage] = useState<AuthLocale | null>(null);
  const locale = language ?? (searchParams.get("lang") === "ne" ? "ne" : "en");
  const { auth: labels, password: t } = messages[locale];
  const account = auth.status === "authenticated" ? auth.user : null;
  const token = useRef<string | null>(null);
  const resetViewActive = useRef(false);
  const submission = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  const feedbackRef = useRef<HTMLParagraphElement>(null);
  const [linkStatus, setLinkStatus] = useState<"reading" | "ready" | "invalid">("reading");
  const [pending, setPending] = useState(false);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [invalidField, setInvalidField] = useState<string | null>(null);
  const [retryUntil, setRetryUntil] = useState<number | null>(null);

  useEffect(() => {
    if (mode !== "reset") return;
    resetViewActive.current = true;
    const forgetToken = () => { token.current = null; };
    function captureLink() {
      const address = new URL(window.location.href);
      const fragmentTokens = new URLSearchParams(address.hash.slice(1)).getAll("token");
      const queryTokens = address.searchParams.getAll("token");
      const candidates = [...fragmentTokens, ...queryTokens];
      if (candidates.length > 0) {
        const cleanPath = address.searchParams.get("lang") === "ne" ? address.pathname + "?lang=ne" : address.pathname;
        window.history.replaceState(null, "", cleanPath);
        if (submission.current) return;
        token.current = candidates.length === 1 && /^[A-Za-z0-9_-]{43}$/.test(candidates[0])
          ? candidates[0]
          : null;
        formRef.current?.reset();
        setFeedback(null);
        setInvalidField(null);
      }
      setLinkStatus(token.current ? "ready" : "invalid");
    }
    captureLink();
    window.addEventListener("hashchange", captureLink);
    window.addEventListener("pagehide", forgetToken);
    return () => {
      window.removeEventListener("hashchange", captureLink);
      window.removeEventListener("pagehide", forgetToken);
      resetViewActive.current = false;
      // Discard the credential when Next hides this route. A synchronous
      // development Strict Mode effect replay leaves the same view active.
      queueMicrotask(() => { if (!resetViewActive.current) forgetToken(); });
    };
  }, [mode]);

  useEffect(() => {
    if (!feedback || pending) return;
    const field = feedback.focusField && formRef.current?.elements.namedItem(feedback.focusField);
    (field instanceof HTMLElement ? field : feedbackRef.current)?.focus();
  }, [feedback, pending]);

  useEffect(() => {
    if (retryUntil === null) return;
    const timer = window.setTimeout(() => setRetryUntil(null), Math.max(0, retryUntil - Date.now()));
    return () => window.clearTimeout(timer);
  }, [retryUntil]);

  const forgot = mode === "forgot";
  const changing = mode === "change";
  const suffix = locale === "ne" ? "?lang=ne" : "";
  const signIn = "/login" + suffix;
  const returnToChange = `/login?redirect=${encodeURIComponent("/privacy/password" + suffix)}${locale === "ne" ? "&lang=ne" : ""}`;
  const title = forgot ? t.forgotTitle : changing ? t.changeTitle : t.resetTitle;
  const subtitle = forgot ? t.forgotDescription : changing ? t.changeDescription : t.resetDescription;
  const submitLabel = forgot ? t.forgotSubmit : changing ? t.changeSubmit : t.resetSubmit;
  const pendingLabel = forgot ? t.forgotPending : changing ? t.changePending : t.resetPending;
  const formVisible = !feedback?.terminal && (forgot || (changing ? !!account : linkStatus === "ready"));
  const localMessages = { ...labels, ...t };
  const feedbackText = feedback?.rateLimit
    ? resolveLocalizedAuthErrors(feedback.rateLimit, labels)[0] ?? t.tryAgain
    : feedback ? localMessages[feedback.key] : null;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submission.current || feedback?.terminal || retryUntil !== null) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const read = (name: string) => String(values.get(name) ?? "");
    const email = read("email").trim();
    const currentPassword = read("current-password");
    const nextPassword = read("new-password");
    const resetToken = token.current;
    if ((changing && !account) || (mode === "reset" && !resetToken)) return;
    let fieldError: { name: string; key: MessageKey } | null = null;
    if (forgot && !validateRecoveryEmail(email)) {
      fieldError = { name: "email", key: "validationEmailInvalid" };
    } else if (changing && !currentPassword) {
      fieldError = { name: "current-password", key: "validationPasswordRequired" };
    } else if (!forgot) {
      const issue = validateNewPassword(nextPassword, read("confirm-password"));
      if (issue) {
        const key = issue === "passwordTooShort" ? "validationPasswordTooShort"
          : issue === "passwordTooLong" ? "validationPasswordTooLong" : "validationPasswordMismatch";
        fieldError = { name: issue === "passwordMismatch" ? "confirm-password" : "new-password", key };
      }
    }
    setInvalidField(fieldError?.name ?? null);
    if (fieldError) {
      setFeedback({ kind: "error", key: fieldError.key, focusField: fieldError.name });
      return;
    }

    submission.current = true;
    setPending(true);
    setFeedback(null);
    try {
      const result = forgot ? await auth.requestPasswordReset(email)
        : account && changing ? await auth.changePassword(account.id, currentPassword, nextPassword)
        : await auth.resetPassword(resetToken!, nextPassword);
      if (result.ok) {
        token.current = null;
        setFeedback({ kind: "success", key: forgot ? "forgotAccepted" : "passwordUpdated", terminal: true });
      } else if (result.code === "RESET_LINK_INVALID") {
        token.current = null;
        setLinkStatus("invalid");
        setFeedback({ kind: "error", key: "invalidLink", terminal: true });
      } else if (result.code === "PASSWORD_UPDATE_UNCONFIRMED") {
        token.current = null;
        setFeedback({ kind: "error", key: "updateUnconfirmed", terminal: true });
      } else if (result.code === "AUTH_REQUIRED") {
        setFeedback({ kind: "error", key: "sessionExpired", terminal: true });
      } else if (result.code === "CURRENT_PASSWORD_REJECTED" || result.code === "NEW_PASSWORD_REJECTED") {
        const current = result.code === "CURRENT_PASSWORD_REJECTED";
        setInvalidField(current ? "current-password" : "new-password");
        setFeedback({ kind: "error", key: current ? "currentPasswordRejected" : "passwordRejected" });
      } else if (result.code === "RATE_LIMITED") {
        const seconds = result.retryAfterSeconds;
        if (seconds) setRetryUntil(Date.now() + Math.min(seconds, 3600) * 1000);
        setFeedback({ kind: "error", key: "errorRateLimitedNoDelay", rateLimit: result });
      } else {
        setFeedback({ kind: "error", key: result.status === 422 ? "tryAgain" : "errorBackendUnavailable" });
      }
      if (!forgot || result.ok) form.reset();
    } finally {
      submission.current = false;
      setPending(false);
    }
  }

  function passwordField(name: string, label: string, describedBy?: string) {
    const description = [describedBy, invalidField === name ? "password-feedback" : null].filter(Boolean).join(" ");
    return <div>
      <label className="block font-semibold" htmlFor={name}>{label}</label>
      <input id={name} name={name} type="password"
        autoComplete={name === "current-password" ? "current-password" : "new-password"}
        className={fieldClasses} required disabled={pending}
        aria-invalid={invalidField === name || undefined}
        aria-describedby={description || undefined} />
    </div>;
  }

  return <AuthPanelLayout
    locale={locale} onLocaleChange={setLanguage} messages={labels} title={title} subtitle={subtitle}
    workspace={changing ? { href: "/privacy" + suffix, label: t.backToPrivacy } : undefined}
  >
    <div className="space-y-4">
      {feedback ? <p
        id="password-feedback" ref={feedbackRef} tabIndex={-1}
        role={feedback.kind === "error" ? "alert" : "status"}
        className={feedback.kind === "error"
          ? "rounded border border-[var(--heritage-error)] bg-[var(--heritage-error-bg)] p-3 text-sm text-[var(--heritage-error)]"
          : "rounded border border-[var(--heritage-success)] bg-[var(--heritage-success-bg)] p-3 text-sm text-[var(--heritage-success)]"}
      >{feedbackText}</p> : null}
      {mode === "reset" && !feedback?.terminal && linkStatus === "reading" ? <p role="status">{t.checkingLink}</p> : null}
      {mode === "reset" && !feedback?.terminal && linkStatus === "invalid" ? <p role="alert">{t.invalidLink}</p> : null}
      {mode === "reset" && linkStatus === "invalid" ? <Link href={"/auth/forgot-password" + suffix} prefetch={false} className={linkClasses}>{t.requestNewLink}</Link> : null}
      {changing && !account && !feedback?.terminal ? (
        auth.status === "checking" ? <p role="status">{labels.checkingSessionBody}</p>
          : auth.status === "unavailable" ? <div className="space-y-2">
            <p role="alert">{labels.unavailableBody}</p>
            <button type="button" className={linkClasses} onClick={() => void auth.retrySession()}>{labels.retrySessionButton}</button>
          </div>
          : <p role="status">{t.sessionExpired}</p>
      ) : null}
      {formVisible ? <form key={account?.id ?? mode} ref={formRef} method="post" noValidate aria-busy={pending} className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
        {forgot ? <div>
          <label className="block font-semibold" htmlFor="recovery-email">{labels.loginEmailLabel}</label>
          <input id="recovery-email" name="email" type="email" autoComplete="username" required
            disabled={pending} className={fieldClasses} aria-invalid={invalidField === "email" || undefined}
            aria-describedby={invalidField === "email" ? "password-feedback" : undefined} />
        </div> : <>
          {changing && account ? <>
            <input type="email" name="username" value={account.email} readOnly autoComplete="username"
              aria-hidden="true" tabIndex={-1} className="sr-only" />
            {passwordField("current-password", t.currentPassword)}
          </> : null}
          {passwordField("new-password", t.newPassword, "password-guidance")}
          <p id="password-guidance" className="account-password-rules">{t.passwordRules}</p>
          {passwordField("confirm-password", t.confirmPassword)}
        </>}
        <button type="submit" className="account-action w-full justify-center disabled:opacity-60"
          disabled={pending || retryUntil !== null}>{pending ? pendingLabel : submitLabel}</button>
        {pending ? <p role="status" className="sr-only">{pendingLabel}</p> : null}
      </form> : null}
      {(!changing || !account || feedback?.terminal) && !(changing && auth.status === "checking") ?
        <Link href={changing && !feedback?.terminal ? returnToChange : signIn} prefetch={false} className={linkClasses}>{t.backToSignIn}</Link> : null}
    </div>
  </AuthPanelLayout>;
}
