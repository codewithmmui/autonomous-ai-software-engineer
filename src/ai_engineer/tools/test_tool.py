"""Test execution tool with complete evidence capture."""

from __future__ import annotations

from typing import Any

from ai_engineer.tools.base import Tool, ToolContext


class RunTestsTool(Tool):
    name = "run_tests"
    description = "Execute a focused or broad test command in the isolated sandbox."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        command = arguments["command"]
        if not isinstance(command, list) or not all(isinstance(token, str) for token in command):
            raise ValueError("command must be a list of string tokens")
        timeout = int(arguments.get("timeout_seconds", 300))
        result = await context.sandbox.execute(command, timeout)
        return result.model_dump(mode="json")
