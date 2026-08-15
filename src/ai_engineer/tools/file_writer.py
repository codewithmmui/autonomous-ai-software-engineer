"""Controlled UTF-8 file writes inside the workspace."""

from __future__ import annotations

from typing import Any

from ai_engineer.tools.base import Tool, ToolContext


class WriteFileTool(Tool):
    name = "write_file"
    description = "Write UTF-8 text to one validated workspace file."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        path = context.guard.validate_write(str(arguments["path"]))
        content = str(arguments["content"])
        if len(content.encode("utf-8")) > 1_000_000:
            raise ValueError("Single tool write exceeds the 1 MB policy limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return {
            "path": path.relative_to(context.workspace).as_posix(),
            "bytes_written": len(content.encode()),
        }
