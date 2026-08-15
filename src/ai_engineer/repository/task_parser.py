"""Parse a small, human-friendly Markdown task format."""

from __future__ import annotations

import re
from pathlib import Path


def parse_task_file(path: Path) -> tuple[str, str, list[str]]:
    content = path.read_text(encoding="utf-8")
    title_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else path.stem.replace("-", " ").title()
    criteria_match = re.search(
        r"^##\s+Acceptance Criteria\s*$\n(.*?)(?=^##\s+|\Z)",
        content,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    criteria: list[str] = []
    if criteria_match:
        criteria = [
            match.group(1).strip()
            for line in criteria_match.group(1).splitlines()
            if (match := re.match(r"^\s*[-*]\s+(?:\[[ xX]\]\s*)?(.+)$", line))
        ]
    description = content
    if title_match:
        description = content[title_match.end() :].strip()
    return title, description, criteria
