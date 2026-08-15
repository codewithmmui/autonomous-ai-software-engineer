"""Read-only Git evidence tools."""

from __future__ import annotations

from typing import Any

from ai_engineer.repository.git import GitClient
from ai_engineer.tools.base import Tool, ToolContext


class GitDiffTool(Tool):
    name = "git_diff"
    description = "Return the current workspace diff."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        _ = arguments
        return {"diff": await GitClient(context.workspace).diff()}


class GitStatusTool(Tool):
    name = "git_status"
    description = "Return concise Git status for the isolated workspace."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        _ = arguments
        return {"status": await GitClient(context.workspace).status()}
