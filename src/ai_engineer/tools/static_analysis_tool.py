"""Static-analysis execution using detected project commands."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ai_engineer.tools.base import Tool, ToolContext


def detect_static_commands(workspace: Path) -> list[list[str]]:
    commands: list[list[str]] = []
    if (workspace / "pyproject.toml").exists():
        mypy_target = "src" if (workspace / "src").is_dir() else "."
        commands.extend(
            (["python", "-m", "ruff", "check", "."], ["python", "-m", "mypy", mypy_target])
        )
    if (workspace / "package.json").exists():
        commands.extend((["npm", "run", "lint"], ["npm", "run", "typecheck"]))
    if (workspace / "go.mod").exists():
        commands.append(["go", "vet", "./..."])
    if (workspace / "Cargo.toml").exists():
        commands.append(["cargo", "clippy", "--", "-D", "warnings"])
    return commands


class StaticAnalysisTool(Tool):
    name = "static_analysis"
    description = "Run an applicable allowlisted static-analysis command in isolation."

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        command = arguments["command"]
        if not isinstance(command, list) or not all(isinstance(token, str) for token in command):
            raise ValueError("command must be a list of string tokens")
        result = await context.sandbox.execute(command, int(arguments.get("timeout_seconds", 300)))
        return result.model_dump(mode="json")
