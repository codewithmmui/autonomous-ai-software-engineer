"""Run measured evaluation tasks when a configured provider credential is present."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from ai_engineer.core.config import Settings
from ai_engineer.core.types import TaskSpec
from ai_engineer.llm.factory import router_factory
from ai_engineer.orchestrator.engine import RunEngine
from ai_engineer.repository.task_parser import parse_task_file
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository


async def main() -> None:
    provider = os.getenv("AI_ENGINEER_DEFAULT_PROVIDER", "openai")
    credential_available = {
        "openai": bool(os.getenv("OPENAI_API_KEY")),
        "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
        "local": bool(os.getenv("AI_ENGINEER_LOCAL_BASE_URL")),
    }.get(provider, False)
    if not credential_available:
        print(
            json.dumps({"status": "NOT RUN", "reason": f"No credentials for {provider}"}, indent=2)
        )
        return
    settings = Settings(default_provider=provider)
    database = Database(settings.database_path)
    await database.initialize()
    runs = RunRepository(database)
    engine = RunEngine(settings, runs, router_factory(settings))
    measurements: list[dict[str, object]] = []
    for definition_path in sorted(Path("examples/evaluation_tasks").glob("*.json")):
        definition = json.loads(definition_path.read_text(encoding="utf-8"))
        title, description, criteria = parse_task_file(Path(definition["task_file"]))
        started = time.monotonic()
        report = await engine.run(
            TaskSpec(
                title=title,
                description=description,
                acceptance_criteria=criteria,
                repository_path=Path(definition["repository"]),
                test_command=definition["visible_test_command"],
            ),
            capture_baseline=True,
        )
        measurements.append(
            {
                "task_id": definition["id"],
                "success": report.evaluation.disposition == "READY_FOR_REVIEW",
                "attempts": report.repair_attempts,
                "model_calls": report.usage.model_calls,
                "runtime_seconds": round(time.monotonic() - started, 3),
                "tests_passed": bool(report.tests and report.tests.passed),
            }
        )
    success_count = sum(bool(item["success"]) for item in measurements)
    result = {
        "status": "COMPLETED",
        "task_count": len(measurements),
        "success_rate": success_count / len(measurements) if measurements else 0,
        "runs": measurements,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
