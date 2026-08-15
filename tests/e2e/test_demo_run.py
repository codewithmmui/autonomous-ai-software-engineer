from pathlib import Path

import pytest

from ai_engineer.core.config import Settings
from ai_engineer.core.exceptions import SandboxUnavailable
from ai_engineer.core.types import BudgetLimits, TaskSpec
from ai_engineer.llm.factory import router_factory
from ai_engineer.orchestrator.engine import RunEngine
from ai_engineer.repository.task_parser import parse_task_file
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_bundled_demo_runs_failure_repair_and_evaluation(tmp_path: Path) -> None:
    repository = Path("examples/sample_buggy_repo").resolve()
    title, description, criteria = parse_task_file(Path("examples/sample_issue.md"))
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'runs.db'}",
        artifacts_dir=tmp_path / "artifacts",
        sandbox_backend="auto",
        model_retries=0,
        budgets=BudgetLimits(max_repair_attempts=2),
    )
    database = Database(settings.database_path)
    await database.initialize()
    runs = RunRepository(database)
    engine = RunEngine(settings, runs, router_factory(settings, "deterministic"))
    try:
        report = await engine.run(
            TaskSpec(
                title=title,
                description=description,
                acceptance_criteria=criteria,
                repository_path=repository,
                test_command=["python", "-m", "pytest", "-q"],
            ),
            capture_baseline=True,
        )
    except SandboxUnavailable:
        pytest.skip("No Docker or macOS Seatbelt sandbox available")
    assert report.baseline_tests is not None and not report.baseline_tests.passed
    assert report.tests is not None and report.tests.passed
    assert report.repair_attempts == 1
    assert report.security_review.status == "pass"
    assert report.evaluation.disposition == "READY_FOR_REVIEW"
    artifact_directory = settings.artifacts_dir / report.run_id
    assert (artifact_directory / "patch.diff").is_file()
    assert (artifact_directory / "summary.md").is_file()
    assert "page must be at least 1" in (artifact_directory / "patch.diff").read_text()
    original = repository / "src/sample_app/pagination.py"
    assert "page must be at least 1" not in original.read_text(encoding="utf-8")
