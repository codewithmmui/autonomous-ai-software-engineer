"""Professional command-line interface for local engineering runs."""

from __future__ import annotations

import asyncio
import json
import shlex
from pathlib import Path
from typing import Annotated

import typer

from ai_engineer.core.config import Settings
from ai_engineer.core.exceptions import AIEngineerError
from ai_engineer.core.types import BudgetLimits, FinalDisposition, TaskSpec
from ai_engineer.llm.factory import router_factory
from ai_engineer.monitoring.logging import configure_logging
from ai_engineer.orchestrator.engine import RunEngine
from ai_engineer.repository.git import GitClient
from ai_engineer.repository.github import GitHubPRPublisher, pull_request_body
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.repository.loader import RepositoryLoader
from ai_engineer.repository.task_parser import parse_task_file
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository

app = typer.Typer(
    name="ai-engineer",
    help="Autonomous, evidence-driven software engineering in isolated workspaces.",
    no_args_is_help=True,
)


async def _persistence(settings: Settings) -> tuple[Database, RunRepository]:
    database = Database(settings.database_path)
    await database.initialize()
    return database, RunRepository(database)


@app.command("run")
def run_command(
    repo: Annotated[Path, typer.Option("--repo", exists=True, file_okay=False, resolve_path=True)],
    task: Annotated[str | None, typer.Option("--task")] = None,
    task_file: Annotated[
        Path | None, typer.Option("--task-file", exists=True, dir_okay=False)
    ] = None,
    max_attempts: Annotated[int, typer.Option("--max-attempts", min=0, max=10)] = 3,
    provider: Annotated[str | None, typer.Option("--provider")] = None,
    sandbox: Annotated[str, typer.Option("--sandbox")] = "auto",
    test_command: Annotated[str | None, typer.Option("--test-command")] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    capture_baseline: Annotated[bool, typer.Option("--capture-baseline")] = False,
    create_pr: Annotated[bool, typer.Option("--create-pr")] = False,
) -> None:
    """Analyze, patch, test, review, and evaluate one repository task."""
    if bool(task) == bool(task_file):
        raise typer.BadParameter("Provide exactly one of --task or --task-file")
    title: str
    description: str
    criteria: list[str]
    if task_file:
        title, description, criteria = parse_task_file(task_file)
    else:
        assert task is not None
        title, description, criteria = task[:200], task, []
    command_tokens = shlex.split(test_command) if test_command else None
    settings = Settings(sandbox_backend=sandbox)
    settings.budgets = BudgetLimits(
        **{**settings.budgets.model_dump(), "max_repair_attempts": max_attempts}
    )
    configure_logging(settings.log_level, json_output=False)

    async def execute() -> None:
        _, runs = await _persistence(settings)
        engine = RunEngine(settings, runs, router_factory(settings, provider))
        specification = TaskSpec(
            title=title,
            description=description,
            acceptance_criteria=criteria,
            repository_path=repo,
            test_command=command_tokens,
        )
        report = await engine.run(specification, dry_run=dry_run, capture_baseline=capture_baseline)
        typer.echo(f"Run: {report.run_id}")
        typer.echo(f"Status: {report.evaluation.disposition}")
        typer.echo(f"Score: {report.evaluation.score:.3f}")
        typer.echo(f"Repairs: {report.repair_attempts}")
        typer.echo(f"Tests: {report.tests.summary if report.tests else 'NOT RUN'}")
        typer.echo(f"Artifacts: {settings.artifacts_dir / report.run_id}")
        if create_pr:
            if report.evaluation.disposition is not FinalDisposition.READY_FOR_REVIEW:
                raise AIEngineerError("PR creation requires READY_FOR_REVIEW")
            patch = await runs.get_patch(report.run_id)
            assert patch is not None
            url = await GitHubPRPublisher().publish(
                repo,
                patch,
                report.run_id,
                title=f"fix: {title}",
                body=pull_request_body(
                    report.root_cause,
                    report.tests.summary if report.tests else "NOT RUN",
                    f"{report.security_review.status.upper()} ({report.security_review.risk})",
                    "Revert the generated commit.",
                ),
            )
            typer.echo(f"Pull request: {url}")

    try:
        asyncio.run(execute())
    except AIEngineerError as error:
        typer.echo(f"Run failed: {error}", err=True)
        raise typer.Exit(code=1) from error


@app.command("inspect")
def inspect_command(
    repo: Annotated[Path, typer.Option("--repo", exists=True, file_okay=False, resolve_path=True)],
) -> None:
    """Inspect repository metadata and index coverage without calling a model."""

    async def execute() -> None:
        loader = RepositoryLoader(repo)
        summary = await loader.summarize()
        index = RepositoryIndex.build(loader)
        typer.echo(summary.model_dump_json(indent=2))
        typer.echo(
            json.dumps(
                {"symbols": len(index.symbols), "indexed_files": len(index.contents)}, indent=2
            )
        )

    asyncio.run(execute())


@app.command("history")
def history_command(limit: Annotated[int, typer.Option(min=1, max=100)] = 20) -> None:
    """List recent local runs."""
    settings = Settings()

    async def execute() -> None:
        _, runs = await _persistence(settings)
        for record in await runs.history(limit):
            prefix = f"{record.run_id}  {record.status:<18}  {record.repository_name:<24}"
            typer.echo(f"{prefix}  {record.title}")

    asyncio.run(execute())


@app.command("show")
def show_command(run_id: str) -> None:
    """Show the saved report for one run."""
    settings = Settings()
    path = settings.artifacts_dir / run_id / "summary.md"
    if not path.is_file():
        raise typer.BadParameter(f"No report found for run {run_id}")
    typer.echo(path.read_text(encoding="utf-8"))


@app.command("apply")
def apply_command(run_id: str) -> None:
    """Explicitly apply a saved, reviewable patch to its original repository."""
    settings = Settings()

    async def execute() -> None:
        _, runs = await _persistence(settings)
        record = await runs.get_run(run_id)
        patch = await runs.get_patch(run_id)
        if record is None or patch is None:
            raise AIEngineerError("Run or patch not found")
        await GitClient(Path(record.repository_path)).apply_patch(patch)
        typer.echo(f"Applied {run_id} to {record.repository_name}. Review with `git diff`.")

    try:
        asyncio.run(execute())
    except AIEngineerError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error


if __name__ == "__main__":
    app()
