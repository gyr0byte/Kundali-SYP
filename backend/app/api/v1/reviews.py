"""Authenticated HTTP endpoints for user review submissions, reviewer queue, and admin release."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message

from app.api.schemas.review import (
    MAX_REVIEW_BODY_BYTES,
    ReviewerQueueListResponse,
    SubmitterReviewListResponse,
)
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_current_user, get_db, get_settings
from app.core.permissions import Permission, UserRole, require_permission, require_role
from app.db.models import ReviewStatus, User
from app.services.review_contracts import (
    PractitionerStats,
    ReviewAuthorizationError,
    ReviewConsentRequiredError,
    ReviewDecisionInput,
    ReviewerQueueItemView,
    ReviewerReviewDetailView,
    ReviewInvalidEvidenceError,
    ReviewResourceNotFoundError,
    ReviewStateConflictError,
    ReviewSubmissionRequest,
    SubmitterReviewView,
)
from app.services.review_service import (
    admin_release_review,
    cancel_review,
    claim_review,
    get_practitioner_stats,
    get_review_for_reviewer,
    get_submitter_review,
    list_review_queue,
    list_submitter_reviews,
    record_review_decision,
    submit_review,
    unclaim_review,
    withdraw_review_consent,
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _error_response(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "detail": detail},
        headers={"Cache-Control": "no-store"},
    )


def _map_review_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ReviewResourceNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    if isinstance(exc, ReviewAuthorizationError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, ReviewStateConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, ReviewConsentRequiredError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "consent_required", "message": str(exc)},
        )
    if isinstance(exc, ReviewInvalidEvidenceError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "invalid_evidence", "message": str(exc)},
        )
    raise exc


class _BoundedReviewRoute(APIRoute):
    """Bound incoming review request bodies before FastAPI buffers or validates JSON."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            declared = request.headers.get("content-length")
            if declared is not None:
                if not declared.isascii() or not declared.isdecimal():
                    return _error_response(400, "invalid_request", "Invalid review request")
                significant = declared.lstrip("0") or "0"
                if len(significant) > len(str(MAX_REVIEW_BODY_BYTES)) or (
                    int(significant) > MAX_REVIEW_BODY_BYTES
                ):
                    return _error_response(413, "request_too_large", "Review request is too large")

            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(chunk) + len(body) > MAX_REVIEW_BODY_BYTES:
                        return _error_response(
                            413, "request_too_large", "Review request is too large"
                        )
                    body.extend(chunk)
            except ClientDisconnect:
                return _error_response(400, "invalid_request", "Incomplete review request")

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


router = APIRouter(tags=["reviews"], route_class=_BoundedReviewRoute)


@router.post(
    "/reviews",
    response_model=SubmitterReviewView,
    status_code=status.HTTP_201_CREATED,
)
def create_review_submission(
    payload: ReviewSubmissionRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
) -> SubmitterReviewView:
    """Submit a single validated reading for astrologer verification with explicit consent."""
    try:
        created = submit_review(
            db,
            submitter_id=current_user.id,
            request=payload,
            settings=settings,
            clock=clock,
            approvals=None,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
    response.headers["Location"] = f"/api/v1/reviews/{created.review_id}"
    return created


@router.get("/reviews", response_model=SubmitterReviewListResponse)
def get_own_reviews(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
) -> SubmitterReviewListResponse:
    """List paginated review submissions owned by the authenticated user."""
    try:
        items, total = list_submitter_reviews(
            db,
            submitter_id=current_user.id,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
    return SubmitterReviewListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/reviews/{review_id}", response_model=SubmitterReviewView)
def get_own_review(
    review_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
) -> SubmitterReviewView:
    """Retrieve a single owned review submission (404 if missing or foreign)."""
    try:
        return get_submitter_review(db, review_id=review_id, submitter_id=current_user.id)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/reviews/{review_id}/cancel", response_model=SubmitterReviewView)
def cancel_own_review(
    review_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> SubmitterReviewView:
    """Cancel an open owned review submission and purge its derived evidence."""
    try:
        return cancel_review(
            db,
            review_id=review_id,
            submitter_id=current_user.id,
            clock=clock,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/reviews/{review_id}/withdraw-consent", response_model=SubmitterReviewView)
def withdraw_own_review_consent(
    review_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> SubmitterReviewView:
    """Withdraw consent on an owned review, purging evidence and redacting decision free-text."""
    try:
        return withdraw_review_consent(
            db,
            review_id=review_id,
            submitter_id=current_user.id,
            clock=clock,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.get("/review/queue", response_model=ReviewerQueueListResponse)
def get_review_queue(
    statuses: list[ReviewStatus] | None = Query(default=None, alias="status", max_length=6),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewerQueueListResponse:
    """Return privacy-minimised review queue summaries for approved astrologers or admins."""
    try:
        items, total = list_review_queue(
            db,
            viewer_id=current_user.id,
            statuses=statuses,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
    return ReviewerQueueListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/review/stats", response_model=PractitionerStats)
def read_practitioner_stats(
    current_user: User = Depends(require_permission(Permission.REVIEW_DECIDE)),
    db: Session = Depends(get_db),
) -> PractitionerStats:
    """Return only the authenticated approved practitioner's decision aggregates."""
    try:
        return get_practitioner_stats(db, viewer_id=current_user.id)
    except ReviewAuthorizationError as exc:
        raise _map_review_error(exc) from None


@router.get("/review/{review_id}", response_model=ReviewerReviewDetailView)
def get_reviewer_detail(
    review_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewerReviewDetailView:
    """Retrieve privacy-minimised evidence for an assigned/historical reviewer or admin."""
    try:
        return get_review_for_reviewer(db, review_id=review_id, viewer_id=current_user.id)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/review/{review_id}/claim", response_model=ReviewerReviewDetailView)
def claim_review_item(
    review_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ReviewerReviewDetailView:
    """Claim an open review item as an active, currently approved astrologer."""
    try:
        return claim_review(
            db,
            review_id=review_id,
            astrologer_id=current_user.id,
            clock=clock,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/review/{review_id}/release", response_model=ReviewerQueueItemView)
def release_review_item(
    review_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ReviewerQueueItemView:
    """Release an active review assignment held by the calling approved astrologer."""
    try:
        return unclaim_review(
            db,
            review_id=review_id,
            astrologer_id=current_user.id,
            clock=clock,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/review/{review_id}/decide", response_model=ReviewerReviewDetailView)
def decide_review_item(
    review_id: uuid.UUID,
    payload: ReviewDecisionInput,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings),
) -> ReviewerReviewDetailView:
    """Record a single practitioner verification decision without publishing knowledge."""
    try:
        return record_review_decision(
            db,
            review_id=review_id,
            astrologer_id=current_user.id,
            decision_input=payload,
            clock=clock,
            settings=settings,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.get(
    "/admin/reviews",
    response_model=ReviewerQueueListResponse,
    tags=["admin"],
)
def admin_list_reviews(
    statuses: list[ReviewStatus] | None = Query(default=None, alias="status", max_length=6),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ReviewerQueueListResponse:
    """List privacy-minimised review summaries for administrative oversight."""
    try:
        items, total = list_review_queue(
            db,
            viewer_id=current_user.id,
            statuses=statuses,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
    return ReviewerQueueListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/admin/reviews/{review_id}",
    response_model=ReviewerReviewDetailView,
    tags=["admin"],
)
def admin_get_review(
    review_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ReviewerReviewDetailView:
    """Inspect a privacy-minimised review detail record for administrative oversight."""
    try:
        return get_review_for_reviewer(db, review_id=review_id, viewer_id=current_user.id)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post(
    "/admin/reviews/{review_id}/release",
    response_model=ReviewerQueueItemView,
    tags=["admin"],
)
def admin_release_review_item(
    review_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ReviewerQueueItemView:
    """Administratively release an active review assignment back to submitted."""
    try:
        return admin_release_review(
            db,
            review_id=review_id,
            admin_id=current_user.id,
            clock=clock,
            ip=_client_ip(request),
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
