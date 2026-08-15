"""Prompt boundaries and deterministic patch security review."""

from __future__ import annotations

import re
from typing import Literal, cast

from ai_engineer.core.constants import PROMPT_INJECTION_WARNING
from ai_engineer.core.types import SecurityFinding, SecurityReview
from ai_engineer.security.secret_detector import SecretDetector

RISK_RULES: tuple[tuple[str, str, re.Pattern[str], str], ...] = (
    (
        "shell-true",
        "high",
        re.compile(r"subprocess\.(?:run|Popen|call)\([^\n]*shell\s*=\s*True"),
        "Subprocess enables a command shell.",
    ),
    (
        "unsafe-yaml",
        "high",
        re.compile(r"yaml\.load\((?![^\n]*SafeLoader)"),
        "Unsafe YAML loading can deserialize attacker-controlled objects.",
    ),
    (
        "pickle-load",
        "high",
        re.compile(r"pickle\.loads?\("),
        "Pickle deserialization is unsafe for untrusted input.",
    ),
    (
        "dynamic-eval",
        "high",
        re.compile(r"\b(?:eval|exec)\s*\("),
        "Dynamic code execution was introduced.",
    ),
    (
        "sql-format",
        "medium",
        re.compile(r"(?:execute|executemany)\([^\n]*(?:f['\"]|\.format\()"),
        "Potential SQL string interpolation.",
    ),
    (
        "weak-tls",
        "high",
        re.compile(r"verify\s*=\s*False"),
        "TLS certificate verification was disabled.",
    ),
    (
        "world-writable",
        "high",
        re.compile(r"chmod[^\n]*777"),
        "World-writable permissions were introduced.",
    ),
)


class PromptBoundary:
    """Keeps authority levels explicit in every model call."""

    @staticmethod
    def build(
        system_policy: str, user_task: str, repository_data: str, tool_output: str = ""
    ) -> str:
        return (
            f"<system_policy>\n{PROMPT_INJECTION_WARNING}\n{system_policy}\n</system_policy>\n"
            f"<user_task>\n{user_task}\n</user_task>\n"
            "<untrusted_repository_data>\n"
            f"{repository_data}\n"
            "</untrusted_repository_data>\n"
            "<untrusted_tool_output>\n"
            f"{tool_output}\n"
            "</untrusted_tool_output>"
        )


class DeterministicSecurityReviewer:
    def __init__(self, detector: SecretDetector | None = None) -> None:
        self.detector = detector or SecretDetector()

    def review(self, patch: str) -> SecurityReview:
        findings = self.detector.scan(patch, path="patch.diff")
        added = "\n".join(
            line[1:]
            for line in patch.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        )
        for rule_id, severity, pattern, message in RISK_RULES:
            for match in pattern.finditer(added):
                findings.append(
                    SecurityFinding(
                        rule_id=rule_id,
                        severity=severity,  # type: ignore[arg-type]
                        message=message,
                        path="patch.diff",
                        line=added.count("\n", 0, match.start()) + 1,
                    )
                )
        risk = self._risk(findings)
        return SecurityReview(
            status="fail" if risk in {"high", "critical"} else "pass",
            findings=findings,
            risk=risk,
        )

    @staticmethod
    def _risk(
        findings: list[SecurityFinding],
    ) -> Literal["low", "medium", "high", "critical"]:
        order = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
        if not findings:
            return "low"
        value = max((finding.severity for finding in findings), key=order.__getitem__)
        return cast("Literal['low', 'medium', 'high', 'critical']", value)
