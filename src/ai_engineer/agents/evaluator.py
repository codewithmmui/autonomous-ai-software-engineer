"""Agent-named facade for deterministic final evaluation."""

from ai_engineer.core.types import (
    EvaluationResult,
    PatchReview,
    SecurityReview,
    TestSuiteResult,
)
from ai_engineer.evaluation.scorer import EvaluationScorer


class FinalEvaluatorAgent:
    def __init__(self, scorer: EvaluationScorer | None = None) -> None:
        self.scorer = scorer or EvaluationScorer()

    async def run(
        self,
        *,
        patch: str,
        tests: TestSuiteResult | None,
        static_analysis: TestSuiteResult | None,
        security: SecurityReview,
        review: PatchReview,
    ) -> EvaluationResult:
        return self.scorer.score(
            patch=patch,
            tests=tests,
            static_analysis=static_analysis,
            security=security,
            review=review,
        )
