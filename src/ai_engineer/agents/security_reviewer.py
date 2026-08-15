"""Dedicated deterministic security gate."""

from ai_engineer.core.types import SecurityReview
from ai_engineer.security.policy import DeterministicSecurityReviewer


class SecurityReviewerAgent:
    def __init__(self) -> None:
        self.reviewer = DeterministicSecurityReviewer()

    async def run(self, patch: str) -> SecurityReview:
        return self.reviewer.review(patch)
