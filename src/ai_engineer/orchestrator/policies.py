"""Run budgets and generated patch policy."""

from __future__ import annotations

import re
from pathlib import Path

from ai_engineer.core.exceptions import BudgetExceeded, PatchError, PathViolation
from ai_engineer.core.types import BudgetLimits, UsageSnapshot
from ai_engineer.security.filesystem_guard import FilesystemGuard


class BudgetTracker:
    def __init__(self, limits: BudgetLimits, usage: UsageSnapshot) -> None:
        self.limits = limits
        self.usage = usage

    def step(self) -> int:
        if self.usage.agent_steps >= self.limits.max_agent_steps:
            raise BudgetExceeded("Maximum agent steps exceeded")
        self.usage.agent_steps += 1
        return self.usage.agent_steps

    def add_execution(self, seconds: float) -> None:
        self.usage.execution_seconds += seconds
        if self.usage.execution_seconds > self.limits.max_execution_seconds:
            raise BudgetExceeded("Maximum sandbox execution time exceeded")

    def set_context(self, tokens: int) -> None:
        self.usage.context_tokens = tokens
        if tokens > self.limits.max_context_tokens:
            raise BudgetExceeded("Context token budget exceeded")


class PatchPolicy:
    def __init__(self, workspace: Path, *, max_changed_lines: int = 5000) -> None:
        self.workspace = workspace
        self.guard = FilesystemGuard(workspace)
        self.max_changed_lines = max_changed_lines

    def validate(self, patch: str) -> list[str]:
        if not patch.strip() or "diff --git " not in patch:
            raise PatchError("Patch must be a non-empty git-style unified diff")
        if "GIT binary patch" in patch or "Binary files " in patch:
            raise PatchError("Generated binary patches are not accepted")
        changed_lines = sum(
            line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
            for line in patch.splitlines()
        )
        if changed_lines > self.max_changed_lines:
            raise PatchError(f"Patch exceeds {self.max_changed_lines} changed lines")
        files = re.findall(r"^diff --git a/(.+?) b/(.+?)$", patch, re.MULTILINE)
        if not files:
            raise PatchError("Patch contains no changed files")
        validated: list[str] = []
        for old, new in files:
            if old == "/dev/null" and new == "/dev/null":
                raise PatchError("Invalid deletion patch")
            for path in {old, new} - {"/dev/null"}:
                try:
                    self.guard.validate_write(path)
                except PathViolation as error:
                    raise PatchError(f"Patch path rejected: {path}") from error
            validated.append(new if new != "/dev/null" else old)
        return list(dict.fromkeys(validated))
