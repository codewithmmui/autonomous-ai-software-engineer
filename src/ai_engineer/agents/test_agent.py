"""Focused-then-broad test execution with immutable evidence records."""

from __future__ import annotations

from ai_engineer.core.types import ExecutionResult, TestSuiteResult
from ai_engineer.monitoring.metrics import TEST_RUNS
from ai_engineer.tools.base import ToolRegistry


class TestAgent:
    async def run(
        self,
        tools: ToolRegistry,
        commands: list[list[str]],
        *,
        timeout_seconds: int,
    ) -> TestSuiteResult:
        deduplicated: list[list[str]] = []
        for command in commands:
            if command and command not in deduplicated:
                deduplicated.append(command)
        results: list[ExecutionResult] = []
        for command in deduplicated:
            raw = await tools.execute(
                "run_tests", {"command": command, "timeout_seconds": timeout_seconds}
            )
            result = ExecutionResult.model_validate(raw)
            results.append(result)
            TEST_RUNS.labels(status="pass" if result.passed else "fail").inc()
            if not result.passed:
                break
        passed = bool(results) and all(result.passed for result in results)
        summary = (
            f"{len(results)} test command(s) passed"
            if passed
            else f"Test command failed with exit code {results[-1].exit_code}"
            if results
            else "No tests executed"
        )
        return TestSuiteResult(results=results, passed=passed, summary=summary)
