from __future__ import annotations

from forgeserve.auth.principal import Principal
from forgeserve.errors import ConflictError, NotFoundError
from forgeserve.feedback.repository import FeedbackRepository
from forgeserve.schemas.feedback import FeedbackCreate, FeedbackRead


class FeedbackService:
    def __init__(self, repository: FeedbackRepository) -> None:
        self._repository = repository

    async def submit(
        self,
        *,
        request_id: str,
        payload: FeedbackCreate,
        principal: Principal,
    ) -> FeedbackRead:
        owner = await self._repository.request_owner(request_id)
        if owner is None or owner != principal.user_id:
            raise NotFoundError(
                code="response_not_found",
                detail="The model response was not found.",
            )
        feedback = await self._repository.create(
            request_id=request_id,
            user_id=principal.user_id,
            rating=payload.rating,
            reason=payload.reason,
            comment=payload.comment,
        )
        if feedback is None:
            raise ConflictError(
                code="feedback_already_submitted",
                detail="Feedback has already been submitted for this response.",
            )
        return FeedbackRead.model_validate(feedback)
