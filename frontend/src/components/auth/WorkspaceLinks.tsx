"use client";

import Link from "next/link";
import { useEffect, useEffectEvent, useState } from "react";
import en from "@/i18n/en.json";
import ne from "@/i18n/ne.json";
import { getApplicationStanding } from "@/lib/api/astrologer";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { canOpenProfessionalWorkspace, workspacePaths, type Workspace } from "@/lib/auth/navigation";
import type { Locale } from "@/lib/kundali/types";
import type { AuthSessionContextValue } from "./AuthSessionProvider";

export function WorkspaceLinks({ session, locale, current, onNavigate }: {
  session: AuthSessionContextValue;
  locale: Locale;
  current: Workspace;
  onNavigate: () => void;
}) {
  const id = session.user?.id;
  const role = session.user?.role;
  const [approvedId, setApprovedId] = useState<string | null>(null);
  const loadStanding = useEffectEvent((accountId: string, signal: AbortSignal) => {
    const config = createScopedAuthConfig(session, accountId, signal);
    return getApplicationStanding(config, signal);
  });

  useEffect(() => {
    if (!id || role !== "astrologer") return;
    const request = new AbortController();
    void loadStanding(id, request.signal).then(
      (standing) => {
        if (!request.signal.aborted) setApprovedId(standing === "approved" ? id : null);
      },
      () => {
        if (!request.signal.aborted) setApprovedId(null);
      },
    );
    return () => request.abort();
  }, [id, role]);

  if (!id || !role || !session.isAuthenticated) return null;
  const t = (locale === "ne" ? ne : en).auth;
  const labels: Record<Workspace, string> = {
    personal: t.personalWorkspace, professional: t.professionalWorkspace, admin: t.adminWorkspace,
  };
  const links: Workspace[] = ["personal"];
  if (canOpenProfessionalWorkspace(role, approvedId === id)) links.push("professional");
  if (role === "admin") links.push("admin");

  return (
    <nav aria-label={t.workspaceNavigation} className="border-b border-[var(--kundali-border-subtle)] py-1">
      {links.map((workspace) => workspace === current ? (
        <span key={workspace} aria-current="page"
          className="flex min-h-11 flex-wrap items-center justify-between gap-x-3 rounded bg-[var(--kundali-strip)] px-2 py-1.5 text-sm font-semibold">
          {labels[workspace]}
          <span className="text-xs font-normal text-[var(--kundali-muted)]">{t.currentWorkspace}</span>
        </span>
      ) : (
        <Link key={workspace} href={`${workspacePaths[workspace]}?lang=${locale}`} onClick={onNavigate}
          prefetch={false}
          className="flex min-h-11 items-center rounded px-2 text-sm font-semibold hover:bg-[var(--kundali-strip)]">
          {labels[workspace]}
        </Link>
      ))}
    </nav>
  );
}
