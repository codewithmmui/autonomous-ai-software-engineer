"""Indexed repository search tool."""

from __future__ import annotations

from typing import Any

from ai_engineer.tools.base import Tool, ToolContext


class SearchRepositoryTool(Tool):
    name = "search_repository"
    description = (
        "Search indexed text, symbols, or related tests without loading the whole repository."
    )

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        if context.index is None:
            raise RuntimeError("Repository index is not available")
        query = str(arguments["query"])
        mode = str(arguments.get("mode", "text"))
        if mode == "symbol":
            values = [item.model_dump(mode="json") for item in context.index.find_symbol(query)]
        elif mode == "tests":
            values = [
                item.model_dump(mode="json") for item in context.index.find_related_tests(query)
            ]
        elif mode == "references":
            values = [item.model_dump(mode="json") for item in context.index.find_references(query)]
        elif mode == "text":
            values = [item.model_dump(mode="json") for item in context.index.search_text(query)]
        else:
            raise ValueError("mode must be text, symbol, references, or tests")
        return {"query": query, "mode": mode, "results": values[:100]}
