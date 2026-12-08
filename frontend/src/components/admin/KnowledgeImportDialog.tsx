"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import type knowledgeEn from "@/i18n/knowledge.en.json";
import {
  importKnowledgeManifest,
  knowledgeIssue,
  MAX_MANIFEST_UPLOAD_BYTES,
  validateKnowledgeManifest,
  type KnowledgeIssue,
  type ManifestImportResponse,
  type ManifestValidationPreview,
} from "@/lib/api/knowledge";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber } from "@/lib/reviews/format";
import { adminButton } from "./AdminDataView";

export type KnowledgeMessages = typeof knowledgeEn;

const primaryBtn =
  "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";

function issueMessage(issue: KnowledgeIssue | "localOversize", kt: KnowledgeMessages): string {
  switch (issue) {
    case "localOversize":
      return kt.importLocalOversize;
    case "too_large":
      return kt.tooLarge;
    case "too_many_chunks":
      return kt.tooManyChunks;
    case "test_collection_forbidden":
      return kt.testCollectionForbidden;
    case "digest_mismatch":
      return kt.digestMismatch;
    case "conflict":
      return kt.conflict;
    case "not_found":
      return kt.notFound;
    case "validation":
      return kt.validationError;
    default:
      return kt.failed;
  }
}

export function KnowledgeImportDialog({
  actorId,
  locale,
  kt,
  onDenied,
  onUnavailable,
  onClose,
  onImported,
}: {
  actorId: string;
  locale: Locale;
  kt: KnowledgeMessages;
  onDenied: (issue: "expired" | "forbidden") => void;
  onUnavailable: () => void;
  onClose: () => void;
  onImported: (result: ManifestImportResponse) => void;
}) {
  const auth = useAuthSession();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const ctrlRef = useRef<AbortController | null>(null);
  const fileId = useId();
  const textareaId = useId();

  const [manifestJson, setManifestJson] = useState("");
  const [preview, setPreview] = useState<ManifestValidationPreview | null>(null);
  const [busy, setBusy] = useState<"validate" | "import" | null>(null);
  const [errorKey, setErrorKey] = useState<KnowledgeIssue | "localOversize" | null>(null);

  useEffect(() => {
    const el = dialogRef.current;
    el?.showModal();
    return () => {
      ctrlRef.current?.abort();
      el?.close();
    };
  }, []);

  async function handleFileChange(file: File | undefined) {
    if (!file) return;
    setPreview(null);
    if (file.size > MAX_MANIFEST_UPLOAD_BYTES) {
      setErrorKey("localOversize");
      return;
    }
    const text = await file.text();
    const bytes = new TextEncoder().encode(text).length;
    if (bytes > MAX_MANIFEST_UPLOAD_BYTES) {
      setErrorKey("localOversize");
      return;
    }
    setErrorKey(null);
    setManifestJson(text);
  }

  async function handleValidate() {
    if (busy || !manifestJson.trim()) return;
    ctrlRef.current?.abort();
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    setBusy("validate");
    setErrorKey(null);
    setPreview(null);
    try {
      const result = await validateKnowledgeManifest(
        createScopedAuthConfig(auth, actorId, ctrl.signal),
        manifestJson,
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) {
        setPreview(result);
      }
    } catch (err) {
      if (ctrl.signal.aborted) return;
      const mapped = knowledgeIssue(err);
      if (mapped === "expired" || mapped === "forbidden") {
        onDenied(mapped);
        return;
      }
      if (mapped === "unavailable") {
        onUnavailable();
        return;
      }
      setErrorKey(mapped);
    } finally {
      if (ctrlRef.current === ctrl) ctrlRef.current = null;
      if (!ctrl.signal.aborted) setBusy(null);
    }
  }

  async function handleImport() {
    if (busy || !preview || preview.conflict_reason) return;
    ctrlRef.current?.abort();
    const ctrl = new AbortController();
    ctrlRef.current = ctrl;
    setBusy("import");
    setErrorKey(null);
    try {
      const result = await importKnowledgeManifest(
        createScopedAuthConfig(auth, actorId, ctrl.signal),
        {
          manifest_json: manifestJson,
          expected_manifest_sha256: preview.manifest_sha256,
        },
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) {
        onImported(result);
      }
    } catch (err) {
      if (ctrl.signal.aborted) return;
      const mapped = knowledgeIssue(err);
      if (mapped === "expired" || mapped === "forbidden") {
        onDenied(mapped);
        return;
      }
      if (mapped === "unavailable") {
        onUnavailable();
        return;
      }
      setErrorKey(mapped);
    } finally {
      if (ctrlRef.current === ctrl) ctrlRef.current = null;
      if (!ctrl.signal.aborted) setBusy(null);
    }
  }

  return (
    <dialog
      data-role-dialog="import"
      ref={dialogRef}
      aria-labelledby="knowledge-import-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto max-h-[90vh] w-[min(44rem,calc(100%-1.5rem))] overflow-y-auto rounded border border-[var(--kundali-border)] bg-white p-4 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55 sm:p-6"
    >
      <div className="flex items-start justify-between gap-3 border-b border-[var(--kundali-border-subtle)] pb-3">
        <h2 id="knowledge-import-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
          {kt.importDialogTitle}
        </h2>
        <button
          type="button"
          className={adminButton}
          disabled={busy !== null}
          onClick={onClose}
        >
          {kt.cancel}
        </button>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-[var(--kundali-muted)]">{kt.importIntro}</p>

      <div className="mt-4 space-y-3">
        <div>
          <label htmlFor={fileId} className="block text-xs font-semibold text-[var(--kundali-ink)]">
            {kt.importFileLabel}
          </label>
          <input
            id={fileId}
            type="file"
            accept=".json,application/json"
            disabled={busy !== null}
            onChange={(event) => void handleFileChange(event.target.files?.[0])}
            className="mt-1 block w-full text-sm text-[var(--kundali-ink)] file:me-3 file:min-h-11 file:rounded file:border file:border-[var(--kundali-border)] file:bg-[var(--kundali-strip)] file:px-3 file:py-2 file:text-xs file:font-semibold file:text-[var(--kundali-navy)]"
          />
        </div>

        <div>
          <label htmlFor={textareaId} className="block text-xs font-semibold text-[var(--kundali-ink)]">
            {kt.importTextareaLabel}
          </label>
          <textarea
            id={textareaId}
            rows={6}
            value={manifestJson}
            disabled={busy !== null}
            onChange={(event) => {
              setManifestJson(event.target.value);
              setPreview(null);
              setErrorKey(null);
            }}
            className="mt-1 w-full rounded border border-[var(--kundali-border)] bg-white p-2.5 font-mono text-xs text-[var(--kundali-ink)]"
          />
        </div>

        {errorKey ? (
          <p
            role="alert"
            className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-3 py-2 text-xs text-[var(--kundali-crimson)]"
          >
            {issueMessage(errorKey, kt)}
          </p>
        ) : null}

        {preview ? (
          <section className="space-y-3 rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] p-3.5 text-sm">
            <h3 className="font-semibold text-[var(--kundali-navy)]">{kt.previewHeading}</h3>
            <dl className="grid grid-cols-1 gap-x-4 gap-y-2 text-xs sm:grid-cols-2">
              <div className="min-w-0">
                <dt className="font-semibold text-[var(--kundali-muted)]">{kt.colSource}</dt>
                <dd className="mt-0.5 font-semibold [overflow-wrap:anywhere]">
                  {preview.title} (
                  <span className="font-mono">
                    {preview.source_id}@{formatReviewNumber(preview.version, locale)}
                  </span>
                  )
                </dd>
              </div>
              <div className="min-w-0">
                <dt className="font-semibold text-[var(--kundali-muted)]">{kt.fieldAuthor}</dt>
                <dd className="mt-0.5 [overflow-wrap:anywhere]">
                  {preview.author}
                  {preview.translator ? ` · ${preview.translator}` : ""}
                </dd>
              </div>
              <div className="min-w-0">
                <dt className="font-semibold text-[var(--kundali-muted)]">{kt.fieldEdition}</dt>
                <dd className="mt-0.5 [overflow-wrap:anywhere]">{preview.edition}</dd>
              </div>
              <div className="min-w-0">
                <dt className="font-semibold text-[var(--kundali-muted)]">{kt.colReadiness}</dt>
                <dd className="mt-0.5 tabular-data">
                  {formatReviewNumber(preview.chunk_count, locale)}
                </dd>
              </div>
            </dl>
            <p className="font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
              {kt.manifestSha}: {preview.manifest_sha256}
            </p>
            {preview.identical_exists ? (
              <p className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-3 py-2 text-xs text-[var(--kundali-ink)]">
                {kt.previewIdentical}
              </p>
            ) : null}
            {preview.conflict_reason ? (
              <p
                role="alert"
                className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-3 py-2 text-xs text-[var(--kundali-crimson)]"
              >
                {kt.previewConflict.replace("{reason}", preview.conflict_reason)}
              </p>
            ) : null}
          </section>
        ) : null}
      </div>

      <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-[var(--kundali-border-subtle)] pt-3">
        <button
          type="button"
          className={adminButton}
          disabled={busy !== null || !manifestJson.trim()}
          onClick={() => void handleValidate()}
        >
          {busy === "validate" ? kt.validating : kt.validateButton}
        </button>
        {preview && !preview.conflict_reason ? (
          <button
            type="button"
            className={primaryBtn}
            disabled={busy !== null}
            onClick={() => void handleImport()}
          >
            {busy === "import" ? kt.importing : kt.confirmImportButton}
          </button>
        ) : null}
      </div>
    </dialog>
  );
}
