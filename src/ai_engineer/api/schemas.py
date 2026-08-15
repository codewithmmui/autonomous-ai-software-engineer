"""Public API schemas deliberately omit host workspace paths."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from ai_engineer.core.types import AllowedOperations, RunStatus


class RunCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=100)
    repository_path: Path
    allowed_operations: AllowedOperations = Field(default_factory=AllowedOperations)
    test_command: list[str] | None = None
    timeout_seconds: int = Field(default=300, ge=1, le=3600)
    capture_baseline: bool = False
    dry_run: bool = False


class RunResponse(BaseModel):
    run_id: str
    title: str
    repository_name: str
    status: RunStatus
    disposition: str | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime


class AcceptedRun(BaseModel):
    run_id: str
    status: RunStatus = RunStatus.PENDING


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str | None = None
    sandbox: str | None = None


class CancelResponse(BaseModel):
    run_id: str
    cancellation_requested: bool
