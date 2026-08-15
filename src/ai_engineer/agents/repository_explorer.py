"""Evidence collection through indexed tools followed by bounded synthesis."""

from __future__ import annotations

import re
from typing import Any

from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import EvidenceReport
from ai_engineer.tools.base import ToolRegistry


class RepositoryExplorerAgent(StructuredAgent[EvidenceReport]):
    stage = "repository_explorer"
    prompt_name = "repository_explorer.md"
    output_model = EvidenceReport

    async def explore(
        self,
        task: str,
        repository_data: Any,
        tools: ToolRegistry,
    ) -> EvidenceReport:
        terms = list(
            dict.fromkeys(
                term.casefold()
                for term in re.findall(r"[A-Za-z_][A-Za-z0-9_]+", task)
                if len(term) > 3
            )
        )[:8]
        evidence: list[dict[str, Any]] = []
        for term in terms:
            result = await tools.execute("search_repository", {"query": term, "mode": "text"})
            evidence.extend(result["results"][:10])
        tests = await tools.execute("search_repository", {"query": task, "mode": "tests"})
        evidence.extend(tests["results"][:20])
        deduplicated = list(
            {
                (item.get("path"), item.get("line"), item.get("text")): item for item in evidence
            }.values()
        )
        return await self.run(
            task=task,
            repository_data=repository_data,
            tool_output={"search_evidence": deduplicated[:80]},
        )
