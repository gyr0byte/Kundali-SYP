"""Independent review endpoints with separate blinded and administrative responses."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import StrictBool
from sqlalchemy.orm import Session

from app.api.v1.reviews import _BoundedReviewRoute, _map_review_error
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_current_user, get_db, get_settings
from app.core.permissions import UserRole, require_role
from app.db.models import User
from app.knowledge.provenance import Record
from app.services import review_agreement as workflow

router = APIRouter(tags=["review agreement"], route_class=_BoundedReviewRoute)


class Consent(Record):
    confirm: StrictBool


class Resolution(Record):
    outcome: workflow.Resolution


@router.post("/reviews/{review_id}/independent-consent", status_code=204)
def consent(
    review_id: UUID,
    payload: Consent,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> None:
    if payload.confirm is not True:
        raise HTTPException(422, "Explicit second-review consent required")
    try:
        workflow.consent(db, owner=user.id, review_id=review_id, now=clock.now())
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.get("/review/independent/queue")
def queue(
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> list[workflow.QueueEntry]:
    try:
        return workflow.queue(db, viewer=user.id, now=clock.now(), offset=offset)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/review/independent/{pair_id}/claim")
def claim(
    pair_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings),
) -> workflow.BlindDetail | None:
    try:
        return workflow.assess(
            db, viewer=user.id, pair_id=pair_id, now=clock.now(), settings=settings
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/review/independent/{pair_id}/decide", status_code=204)
def decide(
    pair_id: UUID,
    rating: workflow.Assessment,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings),
) -> None:
    try:
        workflow.assess(
            db, viewer=user.id, pair_id=pair_id, now=clock.now(), settings=settings, rating=rating
        )
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.get("/admin/reviews/independent/disagreements")
def disagreements(
    offset: int = Query(0, ge=0, le=10000),
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> list[workflow.Disagreement]:
    try:
        return workflow.disagreements(db, admin=admin.id, now=clock.now(), offset=offset)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.get("/admin/reviews/independent/metrics")
def metrics(
    admin: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)
) -> list[workflow.Counts]:
    try:
        return workflow.metrics(db, admin=admin.id)
    except Exception as exc:
        raise _map_review_error(exc) from None


@router.post("/admin/reviews/independent/{pair_id}/resolve", status_code=204)
def resolve(
    pair_id: UUID,
    resolution: Resolution,
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> None:
    try:
        workflow.resolve(
            db, admin=admin.id, pair_id=pair_id, resolution=resolution.outcome, now=clock.now()
        )
    except Exception as exc:
        raise _map_review_error(exc) from None
