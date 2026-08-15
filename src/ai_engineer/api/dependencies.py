"""Application container and bounded background run service."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ai_engineer.api.schemas import RunCreateRequest
from ai_engineer.core.config import Settings
from ai_engineer.core.exceptions import PathViolation
from ai_engineer.core.types import TaskSpec
from ai_engineer.llm.factory import router_factory
from ai_engineer.orchestrator.engine import RunEngine
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository


class RunService:
    def __init__(self, settings: Settings, runs: RunRepository) -> None:
        self.settings = settings
        self.runs = runs
        self.engine = RunEngine(settings, runs, router_factory(settings))
        self.semaphore = asyncio.Semaphore(settings.max_concurrent_runs)
        self.tasks: dict[str, asyncio.Task[None]] = {}

    async def submit(self, request: RunCreateRequest) -> str:
        repository = self._validated_repository(request.repository_path)
        run_id = uuid.uuid4().hex
        task = TaskSpec(
            title=request.title,
            description=request.description,
            acceptance_criteria=request.acceptance_criteria,
            repository_path=repository,
            allowed_operations=request.allowed_operations,
            test_command=request.test_command,
            timeout_seconds=request.timeout_seconds,
        )
        await self.runs.create_run(
            run_id,
            task.title,
            task.description,
            repository,
            {"dry_run": request.dry_run, "capture_baseline": request.capture_baseline},
        )
        background = asyncio.create_task(
            self._execute(task, run_id, request.dry_run, request.capture_baseline),
            name=f"ai-engineer-run-{run_id}",
        )
        self.tasks[run_id] = background
        background.add_done_callback(lambda _task: self.tasks.pop(run_id, None))
        return run_id

    async def _execute(
        self, task: TaskSpec, run_id: str, dry_run: bool, capture_baseline: bool
    ) -> None:
        async with self.semaphore:
            try:
                await self.engine.run(
                    task,
                    run_id=run_id,
                    dry_run=dry_run,
                    capture_baseline=capture_baseline,
                    record_exists=True,
                )
            except Exception:
                # The engine persists typed failure details. Consume the background exception.
                return

    def _validated_repository(self, supplied: Path) -> Path:
        root = self.settings.repository_root.resolve()
        candidate = supplied.resolve()
        if not candidate.is_relative_to(root):
            raise PathViolation(
                "API repositories must be below the configured service working directory"
            )
        if not candidate.is_dir():
            raise PathViolation("Repository does not exist")
        return candidate


@dataclass
class AppContainer:
    settings: Settings
    database: Database
    runs: RunRepository
    service: RunService
    startup_complete: bool = field(default=False)


def build_container(settings: Settings | None = None) -> AppContainer:
    selected = settings or Settings()
    database = Database(selected.database_path)
    runs = RunRepository(database)
    return AppContainer(selected, database, runs, RunService(selected, runs))
