"""Objective gates have final authority; model review contributes only a bounded score."""

from __future__ import annotations

from ai_engineer.core.types import (
    CheckResult,
    EvaluationResult,
    FinalDisposition,
    PatchReview,
    SecurityReview,
    TestSuiteResult,
)
from ai_engineer.evaluation.patch_quality import inspect_patch, minimality_score
from ai_engineer.evaluation.rubric import EvaluationRubric
from ai_engineer.evaluation.test_quality import static_evidence_score, test_evidence_score


class EvaluationScorer:
    def __init__(self, rubric: EvaluationRubric | None = None) -> None:
        self.rubric = rubric or EvaluationRubric()

    def score(
        self,
        *,
        patch: str,
        tests: TestSuiteResult | None,
        static_analysis: TestSuiteResult | None,
        security: SecurityReview,
        review: PatchReview,
    ) -> EvaluationResult:
        metrics = inspect_patch(patch)
        tests_score = test_evidence_score(tests)
        static_score = static_evidence_score(static_analysis)
        security_score = 1.0 if security.status == "pass" else 0.0
        reviewer_score = review.average_score / 10
        scope_score = minimality_score(metrics)
        score = (
            tests_score * self.rubric.tests_weight
            + static_score * self.rubric.static_analysis_weight
            + security_score * self.rubric.security_weight
            + reviewer_score * self.rubric.reviewer_weight
            + scope_score * self.rubric.minimality_weight
        )
        critical_findings = sum(finding.severity == "critical" for finding in security.findings)
        gates = {
            "nonempty_patch": bool(patch.strip()) and bool(metrics.files_changed),
            "tests": tests is not None and bool(tests.results) and tests.passed,
            "static_analysis": static_analysis is None
            or not static_analysis.results
            or static_analysis.passed,
            "security": security.status == "pass" and critical_findings == 0,
            "no_binary_patch": not metrics.has_binary_patch,
        }
        deterministic_passed = all(gates.values())
        ready = deterministic_passed and review.approved and score >= self.rubric.ready_threshold
        patch_detail = (
            f"{len(metrics.files_changed)} files, +{metrics.additions}/-{metrics.deletions}"
        )
        checks = [
            CheckResult(
                name="patch",
                status="pass" if gates["nonempty_patch"] else "fail",
                detail=patch_detail,
                required=True,
            ),
            CheckResult(
                name="tests",
                status="pass" if gates["tests"] else "fail",
                detail=tests.summary if tests else "No test evidence",
                required=True,
            ),
            CheckResult(
                name="static_analysis",
                status=(
                    "skip"
                    if static_analysis is None or not static_analysis.results
                    else "pass"
                    if static_analysis.passed
                    else "fail"
                ),
                detail=static_analysis.summary if static_analysis else "No applicable analyzer",
                required=bool(static_analysis and static_analysis.results),
            ),
            CheckResult(
                name="security",
                status="pass" if gates["security"] else "fail",
                detail=f"risk={security.risk}; findings={len(security.findings)}",
                required=True,
            ),
            CheckResult(
                name="independent_review",
                status="pass" if review.approved else "fail",
                detail=f"average={review.average_score:.1f}/10",
            ),
        ]
        return EvaluationResult(
            score=round(score, 4),
            disposition=(
                FinalDisposition.READY_FOR_REVIEW if ready else FinalDisposition.NEEDS_CHANGES
            ),
            checks=checks,
            deterministic_gates_passed=deterministic_passed,
            rationale=(
                "All deterministic gates and the independent review passed."
                if ready
                else (
                    "One or more deterministic gates, review requirements, "
                    "or score thresholds failed."
                )
            ),
        )
