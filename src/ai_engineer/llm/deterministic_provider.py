"""Credential-free deterministic provider for the checked-in pagination demo only."""

from __future__ import annotations

from ai_engineer.core.exceptions import ProviderError
from ai_engineer.llm.base import LLMRequest, LLMResponse, LLMUsage

SLICE_PATCH = '''diff --git a/src/sample_app/pagination.py b/src/sample_app/pagination.py
--- a/src/sample_app/pagination.py
+++ b/src/sample_app/pagination.py
@@ -10,4 +10,4 @@ def paginate(items: Sequence[T], page: int, page_size: int) -> list[T]:
     """Return one one-based page of items."""
     start = (page - 1) * page_size
-    end = start + page_size - 1
+    end = start + page_size
     return list(items[start:end])
'''

VALIDATION_PATCH = '''diff --git a/src/sample_app/pagination.py b/src/sample_app/pagination.py
--- a/src/sample_app/pagination.py
+++ b/src/sample_app/pagination.py
@@ -8,6 +8,8 @@ T = TypeVar("T")

 def paginate(items: Sequence[T], page: int, page_size: int) -> list[T]:
     """Return one one-based page of items."""
+    if page < 1:
+        raise ValueError("page must be at least 1")
     start = (page - 1) * page_size
     end = start + page_size
     return list(items[start:end])
'''


class DeterministicDemoProvider:
    """Exercises the full loop; deliberately refuses tasks outside the bundled demo."""

    name = "deterministic"
    model = "bundled-pagination-demo-v1"

    def __init__(self) -> None:
        self.coder_calls = 0

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if "pagination" not in request.user_prompt.casefold():
            raise ProviderError(
                "The deterministic provider supports only the bundled pagination demo"
            )
        content = self._content(request.stage)
        return LLMResponse(
            content=content,
            provider=self.name,
            model=self.model,
            usage=LLMUsage(input_tokens=0, output_tokens=0, estimated_cost_usd=0),
            metadata={"fixture": True},
        )

    def _content(self, stage: str) -> dict[str, object]:
        if stage == "task_analyzer":
            return {
                "problem_summary": (
                    "Pagination returns too few items and accepts page numbers below one."
                ),
                "likely_components": ["src/sample_app/pagination.py", "tests/test_pagination.py"],
                "unknowns": [],
                "risks": ["Changing page indexing could break callers expecting one-based pages."],
                "acceptance_criteria": [
                    "A full page contains page_size items when available.",
                    "Page numbers below one raise ValueError.",
                ],
                "recommended_tests": ["python -m pytest -q"],
            }
        if stage == "repository_explorer":
            return {
                "evidence": [
                    {
                        "claim": (
                            "The slice end subtracts one even though Python slice ends "
                            "are exclusive."
                        ),
                        "path": "src/sample_app/pagination.py",
                        "line": 12,
                        "excerpt": "end = start + page_size - 1",
                    },
                    {
                        "claim": "Tests require invalid page zero to raise ValueError.",
                        "path": "tests/test_pagination.py",
                        "line": 17,
                        "excerpt": "with pytest.raises(ValueError)",
                    },
                ],
                "likely_root_cause": (
                    "Exclusive slice arithmetic is off by one and input validation is missing."
                ),
                "inspected_files": ["src/sample_app/pagination.py", "tests/test_pagination.py"],
                "related_tests": ["tests/test_pagination.py"],
            }
        if stage == "planner":
            return {
                "hypothesis": (
                    "Correcting the exclusive slice bound and validating one-based pages "
                    "satisfies the contract."
                ),
                "files_to_modify": ["src/sample_app/pagination.py"],
                "files_to_inspect": ["tests/test_pagination.py"],
                "tests_to_run": [["python", "-m", "pytest", "-q"]],
                "implementation_steps": [
                    "Correct the exclusive end index with the smallest arithmetic change.",
                    "Run focused tests and diagnose any remaining contract failure.",
                    "Add page validation if the invalid-page test remains failing.",
                ],
                "risk_level": "low",
                "rollback_strategy": "Discard the isolated workspace.",
            }
        if stage in {"coder", "coder_repair"}:
            self.coder_calls += 1
            if self.coder_calls == 1:
                return {
                    "diff": SLICE_PATCH,
                    "summary": "Correct the exclusive pagination slice bound.",
                    "rationale": "Python excludes the end index, so subtracting one drops an item.",
                    "criteria_addressed": ["A full page contains page_size items when available."],
                }
            return {
                "diff": VALIDATION_PATCH,
                "summary": "Reject invalid one-based page numbers.",
                "rationale": (
                    "Page zero otherwise creates a negative slice and violates the "
                    "documented contract."
                ),
                "criteria_addressed": ["Page numbers below one raise ValueError."],
            }
        if stage == "debugger":
            return {
                "likely_root_cause": (
                    "The slice is fixed, but paginate still lacks validation for page < 1."
                ),
                "failure_related_to_patch": False,
                "corrective_action": "Add a narrow page < 1 guard that raises ValueError.",
                "files_to_reinspect": ["src/sample_app/pagination.py", "tests/test_pagination.py"],
            }
        if stage == "patch_reviewer":
            return {
                "correctness": 10,
                "minimality": 10,
                "test_quality": 9,
                "security": 10,
                "maintainability": 9,
                "acceptance_criteria": 10,
                "approved": True,
                "findings": [],
            }
        raise ProviderError(f"Unsupported deterministic demo stage: {stage}")
