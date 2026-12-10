import type { ChatTarget } from "./chat.ts";
import { apiRequest, type ApiClientConfig } from "./client.ts";
import type { Locale } from "../kundali/types.ts";

export type Decision = "accepted" | "changes_requested" | "rejected";
type Status = "draft" | "submitted" | Decision | "withdrawn";

export interface ContributionContent {
  title: string;
  language: Locale;
  passage: string;
  applicability: ChatTarget;
  convention: string | null;
  reference: string | null;
  limitations: string;
}

export interface ContributionAuthor {
  attribution: string;
  credential_approved_at: string;
  terms_version: "academic-contribution-v1";
  scope: "restricted-academic-editorial-review";
}

export interface ContributionRevision {
  revision: number;
  content: ContributionContent;
  rights: ContributionAuthor & {
    original_authorship: true;
    submission_rights: true;
    scope_consent: true;
    attribution_consent: true;
    accepted_at: string;
    digest: string;
  };
  editorial: { decision: Decision; reason: string | null; decided_at: string } | null;
}

export interface ContributionSummary {
  id: string;
  title: string;
  language: Locale;
  status: Status;
  version: number;
  current_revision: number;
  updated_at: string;
}

export interface Contribution extends ContributionSummary {
  draft: ContributionContent | null;
  latest: ContributionRevision | null;
  attribution_withdrawn_at: string | null;
}

export interface ContributionPage<T> {
  items: T[];
  next_offset: number | null;
}

const ownerPath = "/astrologer/knowledge-contributions";
const editorialPath = "/admin/knowledge/contributions";
type Request = { config: ApiClientConfig; signal: AbortSignal };
const resource = (root: string, id: string) => `${root}/${encodeURIComponent(id)}`;

export function listContributions(request: Request, editorial: boolean, offset: number) {
  const path = editorial ? editorialPath : ownerPath;
  return apiRequest<ContributionPage<ContributionSummary> & { author?: ContributionAuthor | null }>(
    `${path}?offset=${offset}`, request,
  );
}

export function inspectContribution(request: Request, id: string) {
  return apiRequest<Contribution>(resource(ownerPath, id), request);
}

export function inspectRevision(request: Request, entry: ContributionSummary) {
  return apiRequest<ContributionRevision>(
    `${resource(editorialPath, entry.id)}/revisions/${entry.current_revision}`, request,
  );
}

export function contributionHistory(request: Request, id: string, offset: number) {
  return apiRequest<ContributionPage<ContributionRevision>>(
    `${resource(ownerPath, id)}/revisions?offset=${offset}`, request,
  );
}

export function saveContribution(request: Request, content: ContributionContent, entry?: Contribution) {
  return apiRequest<Contribution>(entry ? resource(ownerPath, entry.id) : ownerPath, {
    ...request, method: entry ? "PATCH" : "POST", body: entry ? { version: entry.version, content } : content,
  });
}

export function submitContribution(request: Request, entry: Contribution, author: ContributionAuthor) {
  return apiRequest<Contribution>(`${resource(ownerPath, entry.id)}/submit`, {
    ...request, method: "POST", body: {
      version: entry.version, terms_version: author.terms_version, attribution: author.attribution,
      original_authorship: true, submission_rights: true, scope_consent: true, attribution_consent: true,
    },
  });
}

export function withdrawContribution(request: Request, entry: Contribution) {
  return apiRequest<Contribution | null>(`${resource(ownerPath, entry.id)}/withdraw`, {
    ...request, method: "POST", body: { version: entry.version },
  });
}

export function decideContribution(request: Request, entry: ContributionSummary, revision: ContributionRevision, decision: Decision, feedback: string) {
  return apiRequest<ContributionRevision>(`${resource(editorialPath, entry.id)}/decisions`, {
    ...request, method: "POST", body: {
      revision: revision.revision, digest: revision.rights.digest, decision, reason: feedback.trim() || null,
    },
  });
}
