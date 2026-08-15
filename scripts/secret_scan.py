"""Dependency-free repository secret scan used locally and as a CI backstop."""

from __future__ import annotations

import sys
from pathlib import Path

from ai_engineer.security.secret_detector import SecretDetector

EXCLUDED = {".git", ".venv", "artifacts", ".ai-engineer", "__pycache__"}


def main() -> int:
    detector = SecretDetector()
    findings = []
    for path in Path(".").rglob("*"):
        if not path.is_file() or any(part in EXCLUDED for part in path.parts):
            continue
        if path.name == ".env" or path.stat().st_size > 1_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(detector.scan(text, path.as_posix()))
    if findings:
        for finding in findings:
            print(f"{finding.severity}: {finding.rule_id}: {finding.path}:{finding.line}")
        return 1
    print("Secret scan passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
