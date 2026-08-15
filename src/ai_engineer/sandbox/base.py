"""Sandbox contract."""

from __future__ import annotations

from typing import Protocol

from ai_engineer.core.types import ExecutionResult


class Sandbox(Protocol):
    name: str

    async def execute(self, command: list[str], timeout_seconds: int) -> ExecutionResult: ...

    async def available(self) -> bool: ...
