"""Purpose-specific persistence methods for run evidence."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ai_engineer.core.types import (
    AgentStepRecord,
    EvaluationResult,
    ExecutionResult,
    RunStatus,
    utc_now,
)
from ai_engineer.storage.database import Database, json_dump
from ai_engineer.storage.models import RunRecord, StepRow


class RunRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def create_run(
        self,
        run_id: str,
        title: str,
        description: str,
        repository_path: Path,
        metadata: dict[str, Any] | None = None,
    ) -> RunRecord:
        now = utc_now()
        resolved = repository_path.resolve()
        await self.database.execute(
            """INSERT INTO runs
            (run_id, title, description, repository_name, repository_path, status,
             metadata_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                title,
                description,
                resolved.name,
                str(resolved),
                RunStatus.PENDING,
                json_dump(metadata or {}),
                now.isoformat(),
                now.isoformat(),
            ),
        )
        record = await self.get_run(run_id)
        assert record is not None
        return record

    async def update_run(
        self,
        run_id: str,
        *,
        status: RunStatus | None = None,
        disposition: str | None = None,
        workspace_path: Path | None = None,
        error: str | None = None,
        cancelled: bool | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        await self.database.execute(
            """UPDATE runs SET
            updated_at = ?,
            status = CASE WHEN ? THEN ? ELSE status END,
            disposition = CASE WHEN ? THEN ? ELSE disposition END,
            workspace_path = CASE WHEN ? THEN ? ELSE workspace_path END,
            error = CASE WHEN ? THEN ? ELSE error END,
            cancelled = CASE WHEN ? THEN ? ELSE cancelled END,
            metadata_json = CASE WHEN ? THEN ? ELSE metadata_json END
            WHERE run_id = ?""",
            (
                utc_now().isoformat(),
                status is not None,
                status,
                disposition is not None,
                disposition,
                workspace_path is not None,
                str(workspace_path) if workspace_path is not None else None,
                error is not None,
                error[:4000] if error is not None else None,
                cancelled is not None,
                int(cancelled) if cancelled is not None else None,
                metadata is not None,
                json_dump(metadata) if metadata is not None else None,
                run_id,
            ),
        )

    async def get_run(self, run_id: str) -> RunRecord | None:
        row = await self.database.fetch_one("SELECT * FROM runs WHERE run_id = ?", (run_id,))
        return self._run_record(row) if row else None

    async def history(self, limit: int = 20) -> list[RunRecord]:
        rows = await self.database.fetch_all(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [self._run_record(row) for row in rows]

    async def add_step(self, step: AgentStepRecord) -> None:
        await self.database.execute(
            """INSERT INTO agent_steps
            (run_id, sequence, agent, status, input_summary, output_json, error,
             started_at, completed_at, duration_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                step.run_id,
                step.sequence,
                step.agent,
                step.status,
                step.input_summary[:1000],
                json_dump(step.output),
                step.error,
                step.started_at.isoformat(),
                step.completed_at.isoformat() if step.completed_at else None,
                step.duration_ms,
            ),
        )

    async def steps(self, run_id: str) -> list[StepRow]:
        rows = await self.database.fetch_all(
            "SELECT * FROM agent_steps WHERE run_id = ? ORDER BY sequence", (run_id,)
        )
        return [
            StepRow(
                id=row["id"],
                run_id=row["run_id"],
                sequence=row["sequence"],
                agent=row["agent"],
                status=row["status"],
                started_at=datetime.fromisoformat(row["started_at"]),
                completed_at=(
                    datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
                ),
                duration_ms=row["duration_ms"],
                input_summary=row["input_summary"],
                output=json.loads(row["output_json"]),
                error=row["error"],
            )
            for row in rows
        ]

    async def add_tool_call(
        self,
        run_id: str,
        tool: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        status: str,
        duration_ms: float,
    ) -> None:
        await self.database.execute(
            """INSERT INTO tool_calls
            (run_id, tool, arguments_json, result_json, status, duration_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                tool,
                json_dump(arguments),
                json_dump(result),
                status,
                duration_ms,
                utc_now().isoformat(),
            ),
        )

    async def tool_calls(self, run_id: str) -> list[dict[str, Any]]:
        rows = await self.database.fetch_all(
            "SELECT * FROM tool_calls WHERE run_id = ? ORDER BY id", (run_id,)
        )
        for row in rows:
            row["arguments"] = json.loads(row.pop("arguments_json"))
            row["result"] = json.loads(row.pop("result_json"))
        return rows

    async def add_model_call(
        self,
        run_id: str,
        stage: str,
        provider: str,
        model: str,
        request_hash: str,
        response_metadata: dict[str, Any],
        input_tokens: int,
        output_tokens: int,
        duration_ms: float,
        status: str,
    ) -> None:
        await self.database.execute(
            """INSERT INTO model_calls
            (run_id, stage, provider, model, request_hash, response_metadata_json,
             input_tokens, output_tokens, duration_ms, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                stage,
                provider,
                model,
                request_hash,
                json_dump(response_metadata),
                input_tokens,
                output_tokens,
                duration_ms,
                status,
                utc_now().isoformat(),
            ),
        )

    async def add_test_result(self, run_id: str, phase: str, result: ExecutionResult) -> None:
        await self.database.execute(
            """INSERT INTO test_results
            (run_id, phase, command_json, exit_code, stdout, stderr, duration_seconds,
             timed_out, sandbox_backend, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id,
                phase,
                json_dump(result.command),
                result.exit_code,
                result.stdout[-100_000:],
                result.stderr[-100_000:],
                result.duration_seconds,
                int(result.timed_out),
                result.sandbox_backend,
                utc_now().isoformat(),
            ),
        )

    async def save_patch(self, run_id: str, patch: str, sha256: str) -> None:
        await self.database.execute(
            """INSERT INTO patches (run_id, patch_text, sha256, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET patch_text=excluded.patch_text,
            sha256=excluded.sha256, created_at=excluded.created_at""",
            (run_id, patch, sha256, utc_now().isoformat()),
        )

    async def get_patch(self, run_id: str) -> str | None:
        row = await self.database.fetch_one(
            "SELECT patch_text FROM patches WHERE run_id = ?", (run_id,)
        )
        return str(row["patch_text"]) if row else None

    async def save_evaluation(self, run_id: str, result: EvaluationResult) -> None:
        await self.database.execute(
            """INSERT INTO evaluations (run_id, result_json, created_at)
            VALUES (?, ?, ?) ON CONFLICT(run_id) DO UPDATE SET
            result_json=excluded.result_json, created_at=excluded.created_at""",
            (run_id, result.model_dump_json(), utc_now().isoformat()),
        )

    @staticmethod
    def _run_record(row: dict[str, Any]) -> RunRecord:
        return RunRecord(
            run_id=row["run_id"],
            title=row["title"],
            description=row["description"],
            repository_name=row["repository_name"],
            repository_path=row["repository_path"],
            workspace_path=row["workspace_path"],
            status=RunStatus(row["status"]),
            disposition=row["disposition"],
            cancelled=bool(row["cancelled"]),
            error=row["error"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
