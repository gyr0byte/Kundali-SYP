"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import en from "@/i18n/privacy.en.json";
import ne from "@/i18n/privacy.ne.json";
import { ApiClientError } from "@/lib/api/client";
import { downloadAccountExport, requestAccountExport } from "@/lib/api/privacy";
import type { AuthSessionUser } from "@/lib/auth/session-client";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewTimestamp } from "@/lib/reviews/format";

const messages = { en, ne };
type FeedbackKey = "exportChanged" | "exportTooLarge" | "exportFailed" | "sessionExpired" | "rateLimited" |
  "serviceUnavailable" | "verificationFailed" | "lastAdmin" | "invalidConfirmation" | "deletionUnconfirmed";
type Feedback = { key: FeedbackKey; retryAt?: number };

const action = "inline-flex min-h-11 items-center justify-center rounded border px-3 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-60";
const secondary = `${action} border-[var(--kundali-border)] bg-white text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)]`;
const primary = `${action} border-[var(--kundali-navy)] bg-[var(--kundali-navy)] text-white hover:bg-[var(--kundali-navy-hover)]`;
const danger = `${action} border-[var(--kundali-crimson)] bg-[var(--kundali-crimson)] text-white hover:brightness-90`;
const dangerOutline = `${action} border-[var(--kundali-crimson-border)] bg-white text-[var(--kundali-crimson)] hover:bg-[var(--kundali-crimson-bg)]`;
const text = "text-sm leading-relaxed text-[var(--kundali-muted)]";

function useCooldown(retryAt?: number) {
  const [elapsedThrough, setElapsedThrough] = useState(0);
  useEffect(() => {
    if (!retryAt) return;
    let timer: ReturnType<typeof setTimeout>;
    function schedule(deadline: number) {
      const remaining = deadline - Date.now();
      if (remaining <= 0) setElapsedThrough(deadline);
      else timer = setTimeout(() => schedule(deadline), Math.min(remaining, 2_147_483_647));
    }
    timer = setTimeout(() => schedule(retryAt), 0);
    return () => clearTimeout(timer);
  }, [retryAt]);
  return (retryAt ?? 0) > elapsedThrough;
}

function retryDeadline(seconds?: number | null) {
  return seconds && seconds > 0 ? Math.min(Date.now() + seconds * 1000, 8_640_000_000_000_000) : undefined;
}

function Notice({ feedback, locale, blocked }: { feedback: Feedback; locale: Locale; blocked: boolean }) {
  const t = messages[locale];
  const wait = blocked && feedback.retryAt
    ? t.retryAfter.replace("{time}", formatReviewTimestamp(new Date(feedback.retryAt).toISOString(), locale, "", true))
    : null;
  return <p role="alert" className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-3 text-sm leading-relaxed text-[var(--kundali-crimson)]">
    {t[feedback.key]}{wait ? <> {wait}</> : null}
  </p>;
}

function PrivacySection({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <section aria-labelledby={id} className="grid gap-3 px-4 py-5 sm:px-6 sm:py-6 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] md:gap-8">
    <h2 id={id} className="text-lg font-semibold leading-snug text-[var(--kundali-navy)]">{title}</h2>
    <div className={`min-w-0 space-y-3 ${text}`}>{children}</div>
  </section>;
}

function DeleteDialog({ locale, feedback, blocked, close, submit }: {
  locale: Locale; feedback: Feedback | null; blocked: boolean; close: () => void;
  submit: (password: string) => Promise<void>;
}) {
  const t = messages[locale];
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const busy = useRef(false);
  const [confirmed, setConfirmed] = useState(false);
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const unconfirmed = feedback?.key === "deletionUnconfirmed";

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    element.showModal();
    cancel.current?.focus();
    return () => element.close();
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current || blocked || unconfirmed || !confirmed || !password) return;
    busy.current = true;
    setPending(true);
    setPassword("");
    try {
      await submit(password);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  function dismiss() {
    if (busy.current) return;
    dialog.current?.close();
    close();
  }

  return <dialog ref={dialog} aria-labelledby="delete-dialog-title" aria-describedby="delete-dialog-live delete-dialog-retained"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}
    className="fixed inset-0 m-auto max-h-[calc(100dvh-1.5rem)] w-[calc(100%-1.5rem)] max-w-lg overflow-auto rounded border border-[var(--kundali-border)] bg-white text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/45">
    <div className="border-b border-[var(--kundali-border)] bg-[var(--kundali-crimson-bg)] px-4 py-4 sm:px-6">
      <h2 id="delete-dialog-title" className="text-xl font-semibold leading-snug text-[var(--kundali-crimson)]">{t.dialogTitle}</h2>
    </div>
    <form method="dialog" className="space-y-4 p-4 sm:p-6" onSubmit={(event) => void onSubmit(event)}>
      <div className={`space-y-2 ${text}`}>
        <p id="delete-dialog-live">{t.deletionLive}</p>
        <p id="delete-dialog-retained">{t.deletionRetained}</p>
      </div>
      {feedback ? <Notice feedback={feedback} locale={locale} blocked={blocked} /> : null}
      {unconfirmed ? null : <fieldset disabled={pending} className="space-y-3">
        <label className="flex min-h-11 items-start gap-2 text-sm leading-relaxed">
          <input type="checkbox" name="confirm" required checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)}
            className="mt-1 size-4 shrink-0 accent-[var(--kundali-navy)]" />
          {t.confirm}
        </label>
        <div className="space-y-1.5">
          <label htmlFor="privacy-password" className="block text-sm font-semibold">{t.password}</label>
          <input id="privacy-password" name="password" type="password" autoComplete="current-password" required
            value={password} onChange={(event) => setPassword(event.target.value)}
            className="kundali-field min-h-11 w-full rounded border bg-white px-3 py-2 text-base" />
        </div>
      </fieldset>}
      <div className="flex flex-wrap gap-2">
        <button ref={cancel} type="button" aria-disabled={pending || undefined} className={secondary} onClick={dismiss}>{t.cancel}</button>
        {unconfirmed ? null : <button type="submit" className={danger} disabled={pending || blocked || !confirmed || !password}>{t.deleteAction}</button>}
      </div>
      {pending ? <p role="status" className={text}>{t.deleting}</p> : null}
    </form>
  </dialog>;
}

function AccountPrivacy({ locale, account }: { locale: Locale; account: AuthSessionUser }) {
  const auth = useAuthSession();
  const t = messages[locale];
  const exportRequest = useRef<AbortController | null>(null);
  const deleteTrigger = useRef<HTMLButtonElement>(null);
  const [exportPending, setExportPending] = useState(false);
  const [exportReady, setExportReady] = useState(false);
  const [exportError, setExportError] = useState<Feedback | null>(null);
  const [showDelete, setShowDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<Feedback | null>(null);
  const exportBlocked = useCooldown(exportError?.retryAt);
  const deleteBlocked = useCooldown(deleteError?.retryAt);
  const unconfirmed = deleteError?.key === "deletionUnconfirmed";
  const knownRole = account.role === "user" || account.role === "astrologer" || account.role === "admin" ? account.role : "unknown";

  useEffect(() => () => exportRequest.current?.abort(), []);

  async function exportData() {
    if (exportRequest.current || Date.now() < (exportError?.retryAt ?? 0)) return;
    const controller = new AbortController();
    exportRequest.current = controller;
    setExportPending(true);
    setExportReady(false);
    setExportError(null);
    const stillOwner = () => auth.getSnapshot().user?.id === account.id;
    try {
      const blob = await requestAccountExport({
        getAccessToken: async () => {
          const token = stillOwner() ? await auth.getAccessToken() : null;
          return stillOwner() ? token : null;
        },
      }, controller.signal);
      if (!controller.signal.aborted && stillOwner()) {
        downloadAccountExport(blob);
        setExportReady(true);
      }
    } catch (error) {
      if (controller.signal.aborted || !stillOwner()) return;
      const failure = error instanceof ApiClientError ? error : null;
      const keys: Partial<Record<number, FeedbackKey>> = { 401: "sessionExpired", 403: "sessionExpired", 409: "exportChanged", 413: "exportTooLarge", 429: "rateLimited", 503: "serviceUnavailable" };
      setExportError({ key: keys[failure?.status ?? 0] ?? "exportFailed", retryAt: retryDeadline(failure?.retryAfterSeconds) });
    } finally {
      exportRequest.current = null;
      if (!controller.signal.aborted) setExportPending(false);
    }
  }

  async function deleteAccount(password: string) {
    if (Date.now() < (deleteError?.retryAt ?? 0) || unconfirmed) return;
    setDeleteError(null);
    try {
      const result = await auth.deleteAccount(account.id, password);
      if (result.ok && result.status === 204) {
        exportRequest.current?.abort();
        window.location.replace(`/account-deleted?lang=${locale}`);
        return;
      }
      const keys: Record<string, FeedbackKey> = {
        AUTH_REQUIRED: "sessionExpired", VERIFICATION_FAILED: "verificationFailed", LAST_ADMIN: "lastAdmin",
        INVALID_CONFIRMATION: "invalidConfirmation", RATE_LIMITED: "rateLimited", ERASURE_UNAVAILABLE: "serviceUnavailable",
        BFF_MISCONFIGURED: "serviceUnavailable", CSRF_HEADER_REQUIRED: "serviceUnavailable", CSRF_ORIGIN_REJECTED: "serviceUnavailable",
      };
      // Use only allowlisted codes. Unknown server/proxy results may follow a commit.
      const code = result.code ?? "";
      setDeleteError({ key: Object.hasOwn(keys, code) ? keys[code] : "deletionUnconfirmed", retryAt: retryDeadline(result.retryAfterSeconds) });
    } catch {
      setDeleteError({ key: "deletionUnconfirmed" });
    }
  }

  function closeDelete() {
    setShowDelete(false);
    if (!deleteBlocked && !unconfirmed) setDeleteError(null);
    deleteTrigger.current?.focus();
  }

  return <>
    <div className="divide-y divide-[var(--kundali-border-subtle)] rounded border border-[var(--kundali-border)] bg-white">
      <PrivacySection id="account-data" title={t.account}>
        <dl className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1.25fr)]">
          <div><dt>{t.email}</dt><dd className="font-semibold text-[var(--kundali-ink)] [overflow-wrap:anywhere]">{account.email}</dd></div>
          <div><dt>{t.role}</dt><dd className="font-semibold text-[var(--kundali-ink)]">{t.roles[knownRole]}</dd></div>
          <div><dt>{t.created}</dt><dd className="tabular-data font-semibold text-[var(--kundali-ink)]"><time dateTime={account.created_at}>{formatReviewTimestamp(account.created_at, locale, "—")}</time></dd></div>
        </dl>
      </PrivacySection>
      <PrivacySection id="data-export" title={t.export}>
        <p>{t.exportInfo}</p>
        <p className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] px-3 py-2 text-[var(--kundali-ink)]">{t.exportWarning}</p>
        <button type="button" className={primary} disabled={exportPending || exportBlocked} onClick={() => void exportData()}>{t.exportAction}</button>
        {exportPending || exportReady ? <p role="status">{exportPending ? t.exportPending : t.exportReady}</p> : null}
        {exportError ? <Notice feedback={exportError} locale={locale} blocked={exportBlocked} /> : null}
      </PrivacySection>
      <PrivacySection id="stored-information" title={t.storage}>
        <p>{t.storageBirth}</p><p>{t.storageChat}</p>
      </PrivacySection>
      <PrivacySection id="data-retention" title={t.retention}>
        <p>{t.retentionActive}</p><p>{t.retentionShared}</p><p>{t.retentionGlobal}</p><p>{t.retentionCopies}</p>
      </PrivacySection>
    </div>
    <div className="mt-5 rounded border border-[var(--kundali-crimson-border)] bg-white">
      <PrivacySection id="account-deletion" title={t.deletion}>
        <p>{t.deletionLive}</p><p>{t.deletionRetained}</p>
        {!showDelete && deleteError ? <Notice feedback={deleteError} locale={locale} blocked={deleteBlocked} /> : null}
        <button ref={deleteTrigger} type="button" aria-disabled={unconfirmed || undefined}
          className={dangerOutline}
          onClick={() => { if (!unconfirmed) setShowDelete(true); }}>{t.openDelete}</button>
        {showDelete ? <DeleteDialog locale={locale} blocked={deleteBlocked} feedback={deleteError} close={closeDelete} submit={deleteAccount} /> : null}
      </PrivacySection>
    </div>
  </>;
}

export function PrivacyWorkspace() {
  const query = useSearchParams();
  const [choice, setChoice] = useState<Locale | null>(null);
  const auth = useAuthSession();
  const locale = choice ?? (query.get("lang") === "ne" || (!query.has("lang") && auth.user?.language === "ne") ? "ne" : "en");
  const t = messages[locale];
  useDocumentLanguage(locale);
  const account = auth.status === "authenticated" ? auth.user : null;
  const workspace = account?.role === "admin" ? "/admin" : account?.role === "astrologer" ? "/astrologer" : "/user";
  const signIn = `/login?redirect=${encodeURIComponent(`/privacy?lang=${locale}`)}${locale === "ne" ? "&lang=ne" : ""}`;

  return <div lang={locale} className="min-h-screen bg-[var(--kundali-cream)] text-[var(--kundali-ink)]">
    <a href="#privacy-main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:bg-white focus:px-3 focus:py-2">{t.skip}</a>
    <header className="bg-[var(--kundali-navy)] px-4 text-white sm:px-6">
      <div className="mx-auto flex min-h-16 max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2 max-[420px]:grid max-[420px]:grid-cols-1">
        <Link href={locale === "ne" ? "/?lang=ne" : "/"} className="inline-flex min-h-11 items-center font-serif text-xl font-semibold">{t.brand}</Link>
        <div className="flex min-w-0 flex-wrap items-center gap-2 sm:gap-4">
          {account ? <Link href={workspace} className="inline-flex min-h-11 items-center rounded px-1 text-sm underline underline-offset-4 hover:text-white/80">{t.workspace}</Link> : null}
          <div role="group" aria-label={t.language} className="kundali-segments ml-auto flex rounded border border-white/35">
            {(["en", "ne"] as const).map((language) => <button key={language} type="button" lang={language} aria-pressed={locale === language}
              onClick={() => setChoice(language)} className={`min-h-11 px-2.5 text-xs font-semibold ${locale === language ? "bg-[var(--kundali-cream)] text-[var(--kundali-navy)]" : "hover:bg-white/10"}`}>
              {language === "en" ? "EN" : "नेपाली"}
            </button>)}
          </div>
        </div>
      </div>
    </header>
    <main id="privacy-main" tabIndex={-1} className="mx-auto max-w-5xl px-4 pt-7 pb-12 sm:px-6 sm:pt-10 xl:px-0">
      <div className="mb-5 space-y-2 sm:mb-7">
        <h1 className="text-3xl font-semibold leading-snug tracking-tight text-[var(--kundali-navy)]">{t.title}</h1>
        <p className={text}>{t.intro}</p>
      </div>
      {account ? <AccountPrivacy key={account.id} account={account} locale={locale} /> :
        <section className="space-y-3 rounded border border-[var(--kundali-border)] bg-white p-4 sm:p-6">
          {auth.status === "checking" ? <p role="status" className={text}>{t.checking}</p> : auth.status === "unavailable" ? <>
            <p role="alert" className={text}>{t.sessionUnavailable}</p>
            <button className={secondary} type="button" onClick={() => void auth.retrySession()}>{t.retrySession}</button>
          </> : <p className={text}>{t.signInHelp}</p>}
          {auth.status !== "checking" ? <Link href={signIn} className={secondary}>{t.signIn}</Link> : null}
        </section>}
    </main>
  </div>;
}
