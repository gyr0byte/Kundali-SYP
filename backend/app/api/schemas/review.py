"""Public HTTP response wrappers and limits for astrologer review endpoints."""

from app.knowledge.provenance import Record
from app.services.review_contracts import (
    ReviewerQueueItemView,
    SubmitterReviewView,
)

MAX_REVIEW_BODY_BYTES = 8192


class SubmitterReviewListResponse(Record):
    """Paginated list of review items owned by the authenticated submitter."""

    items: list[SubmitterReviewView]
    total: int
    limit: int
    offset: int


class ReviewerQueueListResponse(Record):
    """Paginated privacy-minimised review queue summaries."""

    items: list[ReviewerQueueItemView]
    total: int
    limit: int
    offset: int
