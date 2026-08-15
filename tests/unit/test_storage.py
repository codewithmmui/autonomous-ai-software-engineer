from pathlib import Path

import pytest

from ai_engineer.core.types import AgentStepRecord, RunStatus, utc_now
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository


@pytest.mark.asyncio
async def test_run_persistence_and_steps(tmp_path: Path) -> None:
    database = Database(tmp_path / "runs.db")
    await database.initialize()
    runs = RunRepository(database)
    record = await runs.create_run("run-1", "Fix bug", "Description", tmp_path)
    assert record.status is RunStatus.PENDING
    await runs.update_run("run-1", status=RunStatus.ANALYZING)
    await runs.add_step(
        AgentStepRecord(
            run_id="run-1",
            sequence=1,
            agent="analyzer",
            status="success",
            started_at=utc_now(),
            completed_at=utc_now(),
            output={"ok": True},
        )
    )
    updated = await runs.get_run("run-1")
    assert updated is not None and updated.status is RunStatus.ANALYZING
    assert (await runs.steps("run-1"))[0].output == {"ok": True}
    assert await database.ping()
