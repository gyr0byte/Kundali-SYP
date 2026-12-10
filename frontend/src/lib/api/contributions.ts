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

type PromotionBlocker = "credential_unavailable" | "attribution_changed" | "editorial_independence_unverified"
  | "publication_permission_required" | "publication_authorization_required" | "duplicate_release"
  | "tier1_lifecycle_unqualified";

export interface PromotionInspection {
  revision: ContributionRevision;
  binding: Pick<ContributionAuthor, "attribution" | "credential_approved_at"> & {
    contribution_id: string;
    revision: number;
    digest: string;
    language: Locale;
    applicability: ChatTarget;
  };
  blockers: PromotionBlocker[];
  release_status: "unreleased" | "existing_lineage";
}

const ownerPath = "/astrologer/knowledge-contributions";
const editorialPath = "/admin/knowledge/contributions";
type Request = { config: ApiClientConfig; signal: AbortSignal };
const resource = (root: string, id: string) => `${root}/${encodeURIComponent(id)}`;

export type AcademicAction = "grant" | "revoke" | "authorize" | "publish" | "withdraw";
export type AcademicRelease = {
  revision: number;
  digest: string | null;
  attribution: string | null;
  state: "unavailable" | "permission_required" | "authorization_required" | "ready" | "published" | "retired";
  actions: AcademicAction[];
  citation_id: string | null;
  synthetic: true;
};

export function loadAcademicRelease(request: Request, entry: ContributionSummary, editor: boolean) {
  const root = editor ? `${editorialPath}/accepted` : ownerPath;
  return apiRequest<AcademicRelease>(`${resource(root, entry.id)}/revisions/${entry.current_revision}/academic-release`, request);
}

export function changeAcademicRelease(request: Request, entry: ContributionSummary, editor: boolean,
  action: AcademicAction, digest: string, rights: boolean, explanation: boolean) {
  const root = editor ? `${editorialPath}/accepted` : ownerPath;
  return apiRequest<AcademicRelease>(`${resource(root, entry.id)}/academic-release`, {
    ...request, method: "POST", body: { action, revision: entry.current_revision, digest,
      confirm_synthetic: true, confirm_rights: rights, confirm_explanation: explanation },
  });
}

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

export function listAcceptedContributions(request: Request, offset: number) {
  return apiRequest<ContributionPage<ContributionSummary>>(`${editorialPath}/accepted?offset=${offset}`, request);
}

export function inspectPromotion(request: Request, entry: ContributionSummary) {
  return apiRequest<PromotionInspection>(
    `${resource(`${editorialPath}/accepted`, entry.id)}/revisions/${entry.current_revision}`, request,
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

export function saveContributionFromReview(request: Request, reviewId: string, content: ContributionContent) {
  return apiRequest<Contribution>(`${ownerPath}/from-review`, {
    ...request, method: "POST", body: { review_id: reviewId, content, standalone_confirmed: true },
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
