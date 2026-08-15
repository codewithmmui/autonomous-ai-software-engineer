from pathlib import Path

import pytest

from ai_engineer.core.exceptions import PatchError
from ai_engineer.core.types import (
    ExecutionResult,
    PatchReview,
    SecurityReview,
)
from ai_engineer.core.types import (
    TestSuiteResult as SuiteResult,
)
from ai_engineer.evaluation.patch_quality import inspect_patch
from ai_engineer.evaluation.scorer import EvaluationScorer
from ai_engineer.orchestrator.policies import PatchPolicy

VALID_PATCH = """diff --git a/src/app.py b/src/app.py
--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
-broken = True
+broken = False
"""


def approved_review() -> PatchReview:
    return PatchReview(
        correctness=9,
        minimality=10,
        test_quality=9,
        security=10,
        maintainability=9,
        acceptance_criteria=9,
        approved=True,
    )


def passing_tests() -> SuiteResult:
    return SuiteResult(
        results=[ExecutionResult(command=["pytest"], exit_code=0, sandbox_backend="test")],
        passed=True,
        summary="1 passed",
    )


def test_patch_policy_accepts_scoped_diff(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    assert PatchPolicy(tmp_path).validate(VALID_PATCH) == ["src/app.py"]
    metrics = inspect_patch(VALID_PATCH)
    assert metrics.additions == metrics.deletions == 1


@pytest.mark.parametrize(
    "patch",
    [
        "",
        "not a patch",
        "diff --git a/../../etc/passwd b/../../etc/passwd\n",
        "diff --git a/x b/x\nGIT binary patch\n",
    ],
)
def test_patch_policy_rejects_malformed_or_escaping_diff(tmp_path: Path, patch: str) -> None:
    with pytest.raises(PatchError):
        PatchPolicy(tmp_path).validate(patch)


def test_deterministic_evaluation_can_approve() -> None:
    result = EvaluationScorer().score(
        patch=VALID_PATCH,
        tests=passing_tests(),
        static_analysis=SuiteResult(results=[], passed=True, summary="not applicable"),
        security=SecurityReview(status="pass", risk="low"),
        review=approved_review(),
    )
    assert result.deterministic_gates_passed
    assert result.disposition == "READY_FOR_REVIEW"


def test_failing_tests_override_positive_llm_review() -> None:
    tests = passing_tests()
    tests.passed = False
    tests.summary = "1 failed"
    result = EvaluationScorer().score(
        patch=VALID_PATCH,
        tests=tests,
        static_analysis=None,
        security=SecurityReview(status="pass", risk="low"),
        review=approved_review(),
    )
    assert not result.deterministic_gates_passed
    assert result.disposition == "NEEDS_CHANGES"
