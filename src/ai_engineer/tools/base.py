"""Explicit tool contract and audited registry."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_engineer.monitoring.metrics import TOOL_CALLS
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.sandbox.base import Sandbox
from ai_engineer.security.filesystem_guard import FilesystemGuard
from ai_engineer.security.secret_detector import SecretDetector
from ai_engineer.storage.repository import RunRepository


@dataclass
class ToolContext:
    run_id: str
    workspace: Path
    guard: FilesystemGuard
    sandbox: Sandbox
    runs: RunRepository
    index: RepositoryIndex | None = None


class Tool(ABC):
    name: str
    description: str

    @abstractmethod
    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        """Execute a validated operation."""


class ToolRegistry:
    def __init__(self, context: ToolContext, tools: list[Tool]) -> None:
        self.context = context
        self.tools = {tool.name: tool for tool in tools}
        self.detector = SecretDetector()

    async def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in self.tools:
            raise KeyError(f"Unknown tool: {name}")
        started = time.monotonic()
        status = "success"
        result: dict[str, Any] = {}
        try:
            result = await self.tools[name].execute(arguments, self.context)
            return self._sanitize(result)
        except Exception:
            status = "error"
            raise
        finally:
            duration_ms = (time.monotonic() - started) * 1000
            safe_result = self._sanitize(result)
            await self.context.runs.add_tool_call(
                self.context.run_id,
                name,
                self._sanitize(arguments),
                safe_result,
                status,
                duration_ms,
            )
            TOOL_CALLS.labels(tool=name, status=status).inc()

    def _sanitize(self, value: dict[str, Any]) -> dict[str, Any]:
        return {key: self._sanitize_value(item) for key, item in value.items()}

    def _sanitize_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.detector.redact(value[:20_000])[0]
        if isinstance(value, dict):
            return {str(key): self._sanitize_value(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._sanitize_value(item) for item in value[:1_000]]
        if isinstance(value, tuple):
            return [self._sanitize_value(item) for item in value[:1_000]]
        return value
