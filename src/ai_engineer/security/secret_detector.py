"""Secret detection and redaction before persistence or model transmission."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ai_engineer.core.types import SecurityFinding


@dataclass(frozen=True)
class SecretPattern:
    rule_id: str
    pattern: re.Pattern[str]
    replacement: str
    severity: str = "critical"


PATTERNS = (
    SecretPattern(
        "private-key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    SecretPattern(
        "aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[REDACTED_AWS_KEY]"
    ),
    SecretPattern(
        "github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,255}\b"), "[REDACTED_GITHUB_TOKEN]"
    ),
    SecretPattern(
        "openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,200}\b"), "[REDACTED_OPENAI_KEY]"
    ),
    SecretPattern(
        "generic-secret",
        re.compile(
            r"(?i)\b(api[_-]?key|password|secret|token)\b\s*[:=]\s*['\"]([^'\"\s]{12,})['\"]"
        ),
        r"\1=[REDACTED]",
        "high",
    ),
)


class SecretDetector:
    """Scans text conservatively and supports safe context redaction."""

    def scan(self, text: str, path: str | None = None) -> list[SecurityFinding]:
        findings: list[SecurityFinding] = []
        for secret in PATTERNS:
            for match in secret.pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                findings.append(
                    SecurityFinding(
                        rule_id=secret.rule_id,
                        severity=secret.severity,  # type: ignore[arg-type]
                        message="Potential secret detected; value is not included in this finding.",
                        path=path,
                        line=line,
                    )
                )
        return findings

    def redact(self, text: str) -> tuple[str, int]:
        redacted = text
        count = 0
        for secret in PATTERNS:
            redacted, matches = secret.pattern.subn(secret.replacement, redacted)
            count += matches
        return redacted, count
