"""Evidence artifacts generated for every completed run."""

from __future__ import annotations

import json
from pathlib import Path

from ai_engineer.core.types import RunReport


class ArtifactWriter:
    def __init__(self, base_directory: Path) -> None:
        self.base_directory = base_directory

    def write(
        self,
        report: RunReport,
        patch: str,
        tool_calls: list[dict[str, object]],
    ) -> Path:
        directory = self.base_directory / report.run_id
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "patch.diff").write_text(patch, encoding="utf-8")
        (directory / "summary.md").write_text(self._summary(report), encoding="utf-8")
        test_payload = {
            "baseline": report.baseline_tests.model_dump(mode="json")
            if report.baseline_tests
            else None,
            "final": report.tests.model_dump(mode="json") if report.tests else None,
            "static_analysis": (
                report.static_analysis.model_dump(mode="json") if report.static_analysis else None
            ),
        }
        (directory / "test-results.json").write_text(
            json.dumps(test_payload, indent=2), encoding="utf-8"
        )
        (directory / "evaluation.json").write_text(
            report.evaluation.model_dump_json(indent=2), encoding="utf-8"
        )
        (directory / "tool-calls.json").write_text(
            json.dumps(tool_calls, indent=2, default=str), encoding="utf-8"
        )
        (directory / "run.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return directory

    @staticmethod
    def _summary(report: RunReport) -> str:
        tests = report.tests.summary if report.tests else "NOT RUN"
        static = report.static_analysis.summary if report.static_analysis else "NOT RUN"
        files = "\n".join(f"- `{path}`" for path in report.files_changed) or "- None"
        return f"""# Autonomous engineering run `{report.run_id}`

## Task

{report.task}

## Root cause

{report.root_cause}

## Files changed

{files}

## Verification

- Tests: {tests}
- Static analysis: {static}
- Security: {report.security_review.status.upper()} ({report.security_review.risk} risk)
- Patch review: {report.patch_review.average_score:.1f}/10
- Repair attempts: {report.repair_attempts}

## Final status

**{report.evaluation.disposition}** — deterministic score {report.evaluation.score:.3f}
"""
