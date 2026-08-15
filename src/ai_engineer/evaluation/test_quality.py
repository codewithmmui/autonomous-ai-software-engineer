"""Evidence-only test quality helpers."""

from ai_engineer.core.types import TestSuiteResult


def test_evidence_score(result: TestSuiteResult | None) -> float:
    if result is None or not result.results:
        return 0.0
    if not result.passed:
        return 0.0
    return 1.0


def static_evidence_score(result: TestSuiteResult | None) -> float:
    if result is None or not result.results:
        return 1.0
    return 1.0 if result.passed else 0.0
