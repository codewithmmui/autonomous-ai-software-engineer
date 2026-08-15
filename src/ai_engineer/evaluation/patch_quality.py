"""Deterministic diff metrics used by the final scorer."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field


class PatchMetrics(BaseModel):
    files_changed: list[str] = Field(default_factory=list)
    additions: int = 0
    deletions: int = 0
    has_binary_patch: bool = False
    has_test_changes: bool = False

    @property
    def total_changed_lines(self) -> int:
        return self.additions + self.deletions


def inspect_patch(patch: str) -> PatchMetrics:
    files = re.findall(r"^diff --git a/(.+?) b/(.+?)$", patch, re.MULTILINE)
    changed = list(dict.fromkeys(new for _old, new in files))
    additions = sum(
        1 for line in patch.splitlines() if line.startswith("+") and not line.startswith("+++")
    )
    deletions = sum(
        1 for line in patch.splitlines() if line.startswith("-") and not line.startswith("---")
    )
    return PatchMetrics(
        files_changed=changed,
        additions=additions,
        deletions=deletions,
        has_binary_patch="GIT binary patch" in patch or "Binary files " in patch,
        has_test_changes=any(
            "test" in path.casefold() or "spec" in path.casefold() for path in changed
        ),
    )


def minimality_score(metrics: PatchMetrics) -> float:
    lines = metrics.total_changed_lines
    if lines <= 30:
        return 1.0
    if lines <= 100:
        return 0.9
    if lines <= 300:
        return 0.75
    if lines <= 1000:
        return 0.5
    return 0.2
