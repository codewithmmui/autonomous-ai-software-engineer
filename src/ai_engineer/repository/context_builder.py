"""Ranked, budgeted, secret-redacted context selection."""

from __future__ import annotations

import re
from collections import defaultdict

from ai_engineer.core.types import ContextBundle, ContextFile
from ai_engineer.repository.dependency_graph import DependencyGraph
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.security.secret_detector import SecretDetector

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "broken",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "when",
    "with",
}


class ContextBuilder:
    def __init__(
        self,
        index: RepositoryIndex,
        *,
        token_budget: int = 50_000,
        detector: SecretDetector | None = None,
    ) -> None:
        self.index = index
        self.graph = DependencyGraph(index)
        self.token_budget = token_budget
        self.detector = detector or SecretDetector()

    def build(self, task: str, acceptance_criteria: list[str] | None = None) -> ContextBundle:
        combined = " ".join([task, *(acceptance_criteria or [])])
        terms = self._terms(combined)
        scores: dict[str, float] = defaultdict(float)
        reasons: dict[str, list[str]] = defaultdict(list)
        for path, content in self.index.contents.items():
            path_lower = path.casefold()
            content_lower = content.casefold()
            for term in terms:
                occurrences = min(content_lower.count(term), 10)
                if term in path_lower:
                    scores[path] += 8
                    reasons[path].append(f"path matches '{term}'")
                if occurrences:
                    scores[path] += 1.5 * occurrences
                    reasons[path].append(f"content references '{term}'")
            if path.startswith(("tests/", "test/")) or "test_" in path_lower:
                scores[path] *= 1.15
                if scores[path]:
                    reasons[path].append("related test candidate")
        ranked_roots = sorted(scores, key=lambda path: (-scores[path], len(path), path))
        for root in ranked_roots[:12]:
            for neighbor in self.graph.neighbors(root):
                scores[neighbor] += 2
                reasons[neighbor].append(f"import-related to {root}")
        ranked = sorted(scores, key=lambda path: (-scores[path], len(path), path))
        if not ranked:
            ranked = sorted(self.index.contents)[:20]
            for path in ranked:
                scores[path] = 0.1
                reasons[path].append("repository overview fallback")
        chosen: list[ContextFile] = []
        used = 0
        for path in ranked:
            raw = self.index.contents[path]
            redacted, redactions = self.detector.redact(raw)
            estimated = self.estimate_tokens(redacted)
            if used + estimated > self.token_budget:
                continue
            chosen.append(
                ContextFile(
                    path=path,
                    content=redacted,
                    score=round(scores[path], 2),
                    reasons=list(dict.fromkeys(reasons[path])),
                    estimated_tokens=estimated,
                    redactions=redactions,
                )
            )
            used += estimated
        return ContextBundle(
            files=chosen,
            estimated_tokens=used,
            omitted_files=max(0, len(self.index.contents) - len(chosen)),
            query_terms=terms,
        )

    @staticmethod
    def _terms(text: str) -> list[str]:
        values = re.findall(r"[A-Za-z_][A-Za-z0-9_-]+", text.casefold())
        return list(
            dict.fromkeys(value for value in values if len(value) > 2 and value not in STOP_WORDS)
        )[:40]

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return max(1, (len(text) + 3) // 4)
