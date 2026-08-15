"""Workspace-scoped read and directory tools."""

from __future__ import annotations

from typing import Any

from ai_engineer.tools.base import Tool, ToolContext


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a bounded line range from a text file inside the active workspace."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        path = context.guard.validate_read(str(arguments["path"]))
        start = max(1, int(arguments.get("start_line", 1)))
        end = min(start + 499, int(arguments.get("end_line", start + 199)))
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        selected = "\n".join(
            f"{number}: {lines[number - 1]}" for number in range(start, min(end, len(lines)) + 1)
        )
        return {"path": path.relative_to(context.workspace).as_posix(), "content": selected}


class ListDirectoryTool(Tool):
    name = "list_directory"
    description = "List one directory inside the active workspace without following symlinks."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        directory = context.guard.validate_directory(str(arguments.get("path", ".")))
        entries = [
            {
                "name": child.name,
                "type": "symlink"
                if child.is_symlink()
                else "directory"
                if child.is_dir()
                else "file",
            }
            for child in sorted(directory.iterdir())[:500]
        ]
        return {
            "path": directory.relative_to(context.workspace).as_posix() or ".",
            "entries": entries,
        }
