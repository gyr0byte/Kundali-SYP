"""Astrologer application endpoint."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.user import AstrologerApplyRequest, AstrologerProfileResponse
from app.core.dependencies import get_current_user, get_db
from app.db.models import User
from app.services.astrologer_service import apply_for_astrologer

router = APIRouter(tags=["astrologer"])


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
