"""Astrologer application endpoint."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.user import AstrologerApplyRequest, AstrologerProfileResponse
from app.core.dependencies import get_current_user, get_db
from app.db.models import AstrologerProfile, AstrologerStatus, User
from app.services.astrologer_service import apply_for_astrologer

router = APIRouter(tags=["astrologer"])


class ApplicationStatusResponse(BaseModel):
    status: AstrologerStatus | None


@router.get("/astrologer/application", response_model=ApplicationStatusResponse)
def application_status(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    """Return only the signed-in account's application status."""
    response.headers["Cache-Control"] = "no-store"
    standing = db.scalar(
        select(AstrologerProfile.status).where(AstrologerProfile.user_id == current_user.id)
    )
    return ApplicationStatusResponse(status=standing)


@router.post(
    "/astrologer/apply",
    response_model=AstrologerProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply(
    req: AstrologerApplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    """Submit an application to become a credentialed astrologer."""
    try:
        profile = apply_for_astrologer(
            db=db,
            user_id=current_user.id,
            display_name=req.display_name,
            credentials=req.credentials,
            tradition=req.tradition,
        )
        return profile
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None
