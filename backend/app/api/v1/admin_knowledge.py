"""Authenticated administrator endpoints for controlled knowledge publication and approvals."""

from __future__ import annotations

import hmac
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message

from app.api.schemas.knowledge import (
    MAX_KNOWLEDGE_ACTION_BODY_BYTES,
    MAX_MANIFEST_HTTP_BODY_BYTES,
    ChunkEditorialApproveRequest,
    ChunkEditorialRejectRequest,
    DisplayApprovalListResponse,
    DisplayApprovalRecord,
    DisplayApproveRequest,
    DisplayRevokeRequest,
    EditorialStatus,
    ExplanationReviewRequest,
    KnowledgeChunkDetail,
    KnowledgeChunkListResponse,
    KnowledgeSourceDetail,
    KnowledgeSourceListResponse,
    KnowledgeWithdrawalResponse,
    ManifestImportRequest,
    ManifestImportResponse,
    ManifestValidateRequest,
    ManifestValidationPreview,
    RightsClearanceStatus,
    RightsClearRequest,
    RightsRejectRequest,
    SourceCollection,
    SourcePublishRequest,
    SourceWithdrawRequest,
)
from app.core.clock import Clock
from app.core.dependencies import get_clock, get_editorial_db
from app.core.permissions import Permission, require_permission
from app.db.connection import (
    DatabaseConfigurationError,
    DatabaseConnectionError,
    EditorialDatabaseUnavailableError,
)
from app.db.models import KnowledgeSource, User
from app.knowledge.chunking import Topic
from app.services.knowledge_admin_service import (
    KnowledgeAdminValidationError,
    ServingStateFilter,
    _to_approval_record,
    assert_source_manifest_digest,
    build_source_detail,
    get_knowledge_source_detail,
    get_source_chunk_detail,
    list_knowledge_sources,
    list_source_chunks,
    list_source_display_approvals,
    resolve_chunk_for_action,
    validate_manifest_upload,
    verify_active_editorial_admin,
)
from app.services.knowledge_publication_service import (
    KnowledgeAuthorizationError,
    KnowledgeNotFoundError,
    KnowledgeNoUsablePassagesError,
    KnowledgeStateConflictError,
    KnowledgeValidationError,
    approve_chunk_editorial,
    approve_passage_display,
    clear_source_rights,
    ingest_draft_manifest,
    publish_source_release,
    reject_chunk_editorial,
    reject_source_rights,
    review_passage_explanation,
    revoke_passage_display,
    withdraw_source_release,
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _error_response(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "detail": detail},
        headers={"Cache-Control": "no-store"},
    )


def _map_knowledge_error(exc: Exception) -> HTTPException:
    if isinstance(
        exc,
        (
            EditorialDatabaseUnavailableError,
            DatabaseConfigurationError,
            DatabaseConnectionError,
            OperationalError,
            InterfaceError,
        ),
    ):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "editorial_unavailable",
                "message": "Editorial administration is currently unavailable.",
            },
        )
    if isinstance(exc, KnowledgeAuthorizationError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, KnowledgeNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, KnowledgeNoUsablePassagesError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "no_usable_passages", "message": str(exc)},
        )
    if isinstance(exc, KnowledgeStateConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "conflict", "message": str(exc)},
        )
    if isinstance(exc, KnowledgeAdminValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": exc.code, "message": str(exc)},
        )
    if isinstance(exc, KnowledgeValidationError):
        msg = str(exc)
        is_digest = "digest" in msg.lower() or "sha-256" in msg.lower()
        code = "digest_mismatch" if is_digest else "validation_error"
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": code, "message": msg},
        )
    raise exc


class BoundedKnowledgeRoute(APIRoute):
    """Bound incoming editorial request payloads before FastAPI buffers JSON."""

    action_body_limit = MAX_KNOWLEDGE_ACTION_BODY_BYTES

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            is_manifest = request.url.path.rstrip("/").endswith(
                ("/manifests/validate", "/manifests/import")
            )
            limit_bytes = MAX_MANIFEST_HTTP_BODY_BYTES if is_manifest else self.action_body_limit
            declared = request.headers.get("content-length")
            if declared is not None:
                if not declared.isascii() or not declared.isdecimal():
                    return _error_response(400, "invalid_request", "Invalid knowledge request")
                significant = declared.lstrip("0") or "0"
                if len(significant) > len(str(limit_bytes)) or int(significant) > limit_bytes:
                    return _error_response(
                        413, "request_too_large", "Knowledge request is too large"
                    )

            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(chunk) + len(body) > limit_bytes:
                        return _error_response(
                            413, "request_too_large", "Knowledge request is too large"
                        )
                    body.extend(chunk)
            except ClientDisconnect:
                return _error_response(400, "invalid_request", "Incomplete knowledge request")

            raw = bytes(body)
            delivered = False

            async def receive() -> Message:
                nonlocal delivered
                if delivered:
                    return await request.receive()
                delivered = True
                return {"type": "http.request", "body": raw, "more_body": False}

            try:
                return await handler(Request(request.scope, receive))
            except (StarletteHTTPException, RequestValidationError):
                raise

        return bounded


router = APIRouter(
    prefix="/admin/knowledge",
    tags=["admin-knowledge"],
    route_class=BoundedKnowledgeRoute,
)


@router.get("/sources", response_model=KnowledgeSourceListResponse)
def get_knowledge_sources(
    q: str | None = Query(default=None, max_length=120),
    rights_clearance_status: RightsClearanceStatus | None = None,
    enabled: bool | None = None,
    collection: SourceCollection | None = None,
    tier: int | None = Query(default=None, ge=2, le=3),
    serving_state: ServingStateFilter | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> KnowledgeSourceListResponse:
    """List knowledge source releases with clearance, approval, and serving counts."""
    try:
        return list_knowledge_sources(
            db,
            actor_id=current_user.id,
            q=q,
            rights_clearance_status=rights_clearance_status,
            enabled=enabled,
            collection=collection,
            tier=tier,
            serving_state=serving_state,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.get("/sources/{source_id}/{version}", response_model=KnowledgeSourceDetail)
def get_knowledge_source(
    source_id: str,
    version: int,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> KnowledgeSourceDetail:
    """Return full provenance, rights, lifecycle metadata, and publication readiness."""
    try:
        return get_knowledge_source_detail(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.get("/sources/{source_id}/{version}/chunks", response_model=KnowledgeChunkListResponse)
def get_knowledge_source_chunks(
    source_id: str,
    version: int,
    editorial_status: EditorialStatus | None = None,
    display_approved: bool | None = None,
    topic: Topic | None = None,
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> KnowledgeChunkListResponse:
    """List passages for a release with editorial, safety, and display-approval status."""
    try:
        return list_source_chunks(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
            editorial_status=editorial_status,
            display_approved=display_approved,
            topic=topic,
            q=q,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.get(
    "/sources/{source_id}/{version}/chunks/{chunk_key}",
    response_model=KnowledgeChunkDetail,
)
def get_knowledge_chunk_detail(
    source_id: str,
    version: int,
    chunk_key: str,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> KnowledgeChunkDetail:
    """Inspect exact passage text, locator, applicability, checksum, and active display approval."""
    try:
        return get_source_chunk_detail(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.get("/sources/{source_id}/{version}/approvals", response_model=DisplayApprovalListResponse)
def get_knowledge_source_approvals(
    source_id: str,
    version: int,
    approval_status: str | None = Query(
        default=None, alias="status", pattern=r"^(active|revoked|superseded)$"
    ),
    citation_id: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> DisplayApprovalListResponse:
    """List display-approval and revocation history for a source release."""
    try:
        return list_source_display_approvals(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
            status=approval_status,
            citation_id_filter=citation_id,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/manifests/validate", response_model=ManifestValidationPreview)
def validate_manifest_endpoint(
    payload: ManifestValidateRequest,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> ManifestValidationPreview:
    """Validate and preview a draft knowledge manifest without writing to the database."""
    try:
        _, preview = validate_manifest_upload(
            db,
            actor_id=current_user.id,
            raw_json=payload.manifest_json,
        )
        return preview
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/manifests/import", response_model=ManifestImportResponse)
def import_manifest_endpoint(
    payload: ManifestImportRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
) -> ManifestImportResponse:
    """Import a validated production manifest strictly as a disabled, pending draft release."""
    try:
        manifest, preview = validate_manifest_upload(
            db,
            actor_id=current_user.id,
            raw_json=payload.manifest_json,
        )
        if not hmac.compare_digest(preview.manifest_sha256, payload.expected_manifest_sha256):
            raise KnowledgeAdminValidationError(
                "Manifest digest does not match validated preview",
                code="digest_mismatch",
            )
        if preview.conflict_reason is not None:
            raise KnowledgeStateConflictError(preview.conflict_reason)

        result = ingest_draft_manifest(
            db,
            manifest=manifest,
            actor_id=current_user.id,
            allow_test=False,
            ip=_client_ip(request),
        )
        detail = get_knowledge_source_detail(
            db,
            actor_id=current_user.id,
            source_id=result.source_id,
            version=result.version,
        )
        if result.inserted:
            response.status_code = status.HTTP_201_CREATED
            response.headers["Location"] = (
                f"/api/v1/admin/knowledge/sources/{result.source_id}/{result.version}"
            )
        else:
            response.status_code = status.HTTP_200_OK
        return ManifestImportResponse(
            source_id=result.source_id,
            version=result.version,
            chunk_count=result.chunk_count,
            inserted=result.inserted,
            source=detail,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/sources/{source_id}/{version}/rights/clear", response_model=KnowledgeSourceDetail)
def clear_source_rights_endpoint(
    source_id: str,
    version: int,
    payload: RightsClearRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeSourceDetail:
    """Record explicit human rights clearance separately from manifest-asserted rights."""
    try:
        source = clear_source_rights(
            db,
            source_id=source_id,
            version=version,
            actor_id=current_user.id,
            review_reference=payload.review_reference,
            clock=clock,
            expected_manifest_sha256=payload.expected_manifest_sha256,
            ip=_client_ip(request),
        )
        return build_source_detail(db, source)
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/sources/{source_id}/{version}/rights/reject", response_model=KnowledgeSourceDetail)
def reject_source_rights_endpoint(
    source_id: str,
    version: int,
    payload: RightsRejectRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeSourceDetail:
    """Reject source rights clearance and revoke any staged active display approvals."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        assert_source_manifest_digest(
            db,
            source_id=source_id,
            version=version,
            expected_manifest_sha256=payload.expected_manifest_sha256,
        )
        source = reject_source_rights(
            db,
            source_id=source_id,
            version=version,
            actor_id=current_user.id,
            reason=payload.reason,
            clock=clock,
            ip=_client_ip(request),
        )
        return build_source_detail(db, source)
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post(
    "/sources/{source_id}/{version}/chunks/{chunk_key}/editorial/approve",
    response_model=KnowledgeChunkDetail,
)
def approve_chunk_editorial_endpoint(
    source_id: str,
    version: int,
    chunk_key: str,
    payload: ChunkEditorialApproveRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeChunkDetail:
    """Record editorial approval for one inspected passage without approving public display."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        resolve_chunk_for_action(
            db,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
            expected_citation_id=payload.citation_id,
            expected_content_sha256=payload.expected_content_sha256,
        )
        approve_chunk_editorial(
            db,
            citation_id=payload.citation_id,
            actor_id=current_user.id,
            review_reference=payload.review_reference,
            clock=clock,
            expected_content_sha256=payload.expected_content_sha256,
            ip=_client_ip(request),
        )
        return get_source_chunk_detail(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post(
    "/sources/{source_id}/{version}/chunks/{chunk_key}/editorial/reject",
    response_model=KnowledgeChunkDetail,
)
def reject_chunk_editorial_endpoint(
    source_id: str,
    version: int,
    chunk_key: str,
    payload: ChunkEditorialRejectRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeChunkDetail:
    """Reject a passage editorially and revoke any active display approval for that citation."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        resolve_chunk_for_action(
            db,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
            expected_citation_id=payload.citation_id,
            expected_content_sha256=payload.expected_content_sha256,
        )
        reject_chunk_editorial(
            db,
            citation_id=payload.citation_id,
            actor_id=current_user.id,
            reason=payload.reason,
            clock=clock,
            ip=_client_ip(request),
        )
        return get_source_chunk_detail(
            db,
            actor_id=current_user.id,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post(
    "/sources/{source_id}/{version}/chunks/{chunk_key}/display/approve",
    response_model=DisplayApprovalRecord,
    status_code=status.HTTP_201_CREATED,
)
def approve_passage_display_endpoint(
    source_id: str,
    version: int,
    chunk_key: str,
    payload: DisplayApproveRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> DisplayApprovalRecord:
    """Create an exact-text display approval bound to citation, SHA-256, language, and version."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        resolve_chunk_for_action(
            db,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
            expected_citation_id=payload.citation_id,
        )
        approval = approve_passage_display(
            db,
            citation_id=payload.citation_id,
            expected_content_sha256=payload.expected_content_sha256,
            expected_language=payload.expected_language,
            expected_source_version=payload.expected_source_version,
            actor_id=current_user.id,
            review_reference=payload.review_reference,
            explanation_for=payload.explanation_for,
            clock=clock,
            ip=_client_ip(request),
        )
        return _to_approval_record(approval)
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post(
    "/sources/{source_id}/{version}/chunks/{chunk_key}/explanation/review",
    response_model=DisplayApprovalRecord,
)
def review_passage_explanation_endpoint(
    source_id: str,
    version: int,
    chunk_key: str,
    payload: ExplanationReviewRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> DisplayApprovalRecord:
    """Attest or remove explanation purpose on the exact display approval inspected."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        resolve_chunk_for_action(
            db,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
            expected_citation_id=payload.citation_id,
        )
        approval = review_passage_explanation(
            db,
            citation_id=payload.citation_id,
            expected_approval_id=payload.expected_approval_id,
            expected_content_sha256=payload.expected_content_sha256,
            expected_language=payload.expected_language,
            expected_source_version=payload.expected_source_version,
            expected_applicability=payload.expected_applicability,
            attest=payload.decision == "attest",
            actor_id=current_user.id,
            review_reference=payload.review_reference,
            clock=clock,
            ip=_client_ip(request),
        )
        return _to_approval_record(approval)
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post(
    "/sources/{source_id}/{version}/chunks/{chunk_key}/display/revoke",
    response_model=DisplayApprovalRecord,
)
def revoke_passage_display_endpoint(
    source_id: str,
    version: int,
    chunk_key: str,
    payload: DisplayRevokeRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> DisplayApprovalRecord:
    """Revoke an active exact-text display approval while preserving audit history."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        resolve_chunk_for_action(
            db,
            source_id=source_id,
            version=version,
            chunk_key=chunk_key,
            expected_citation_id=payload.citation_id,
        )
        approval = revoke_passage_display(
            db,
            citation_id=payload.citation_id,
            actor_id=current_user.id,
            reason=payload.reason,
            clock=clock,
            ip=_client_ip(request),
        )
        return _to_approval_record(approval)
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/sources/{source_id}/{version}/publish", response_model=KnowledgeSourceDetail)
def publish_source_release_endpoint(
    source_id: str,
    version: int,
    payload: SourcePublishRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeSourceDetail:
    """Publish a cleared release atomically, requiring usable display approvals by default."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        assert_source_manifest_digest(
            db,
            source_id=source_id,
            version=version,
            expected_manifest_sha256=payload.expected_manifest_sha256,
        )
        published = publish_source_release(
            db,
            source_id=source_id,
            version=version,
            actor_id=current_user.id,
            publication_review=payload.publication_review,
            clock=clock,
            ip=_client_ip(request),
            require_display_approval=True,
        )
        return build_source_detail(db, published)
    except HTTPException:
        raise
    except Exception as exc:
        raise _map_knowledge_error(exc) from None


@router.post("/sources/{source_id}/{version}/withdraw", response_model=KnowledgeWithdrawalResponse)
def withdraw_source_release_endpoint(
    source_id: str,
    version: int,
    payload: SourceWithdrawRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    db: Session = Depends(get_editorial_db),
    clock: Clock = Depends(get_clock),
) -> KnowledgeWithdrawalResponse:
    """Withdraw a release and execute mandatory active-record review cleanup when rights fail."""
    try:
        verify_active_editorial_admin(db, current_user.id)
        assert_source_manifest_digest(
            db,
            source_id=source_id,
            version=version,
            expected_manifest_sha256=payload.expected_manifest_sha256,
        )
        outcome = withdraw_source_release(
            db,
            source_id=source_id,
            version=version,
            actor_id=current_user.id,
            reason=payload.reason,
            clock=clock,
            rights_withdrawn=payload.rights_withdrawn,
            ip=_client_ip(request),
        )
        refreshed = db.get(KnowledgeSource, (source_id, version))
        if refreshed is None:
            raise KnowledgeNotFoundError("Knowledge source release not found")
        return KnowledgeWithdrawalResponse(
            source_id=outcome.source_id,
            version=outcome.version,
            rights_withdrawn=outcome.rights_withdrawn,
            revoked_approval_count=outcome.revoked_approval_count,
            purged_review_count=outcome.purged_review_count,
            review_evidence_erased=outcome.review_evidence_erased,
            source=build_source_detail(db, refreshed),
        )
    except Exception as exc:
        raise _map_knowledge_error(exc) from None
