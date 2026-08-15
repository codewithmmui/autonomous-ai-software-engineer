"""Storage-facing records intentionally exclude raw model prompts and secrets."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ai_engineer.core.types import RunStatus


class RunRecord(BaseModel):
    run_id: str
    title: str
    description: str
    repository_name: str
    repository_path: str
    status: RunStatus
    created_at: datetime
    updated_at: datetime
    error: str | None = None
    disposition: str | None = None
    workspace_path: str | None = None
    cancelled: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class StepRow(BaseModel):
    id: int
    run_id: str
    sequence: int
    agent: str
    status: str
    started_at: datetime
    completed_at: datetime | None
    duration_ms: float | None
    input_summary: str
    output: dict[str, Any]
    error: str | None
