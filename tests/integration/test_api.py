import asyncio
import hashlib
from pathlib import Path

from fastapi.testclient import TestClient

from ai_engineer.api.main import create_app
from ai_engineer.core.config import Settings
from ai_engineer.core.types import AgentStepRecord, RunStatus, utc_now


def test_health_metrics_and_missing_run(tmp_path: Path) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        artifacts_dir=tmp_path / "runs",
        sandbox_backend="disabled",
        repository_root=tmp_path,
    )
    with TestClient(create_app(settings)) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert client.get("/metrics").status_code == 200
        assert client.get("/runs/missing").status_code == 404
        assert client.get("/ready").status_code == 503


def test_api_rejects_repository_outside_configured_root(tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        artifacts_dir=tmp_path / "runs",
        sandbox_backend="disabled",
        repository_root=root,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/runs",
            json={
                "title": "x",
                "description": "y",
                "repository_path": str(tmp_path),
            },
        )
        assert response.status_code == 400


def test_run_evidence_endpoints_and_cancellation(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        artifacts_dir=tmp_path / "runs",
        sandbox_backend="disabled",
        repository_root=tmp_path,
    )
    patch = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1 +1 @@
-broken = True
+broken = False
"""
    with TestClient(create_app(settings)) as client:
        runs = client.app.state.container.runs

        async def seed() -> None:
            await runs.create_run("run-api", "Fix", "Fix behavior", repository)
            await runs.add_step(
                AgentStepRecord(
                    run_id="run-api",
                    sequence=1,
                    agent="analyzer",
                    status="success",
                    output={"evidence": True},
                    started_at=utc_now(),
                    completed_at=utc_now(),
                )
            )
            await runs.save_patch("run-api", patch, hashlib.sha256(patch.encode()).hexdigest())

        asyncio.run(seed())
        record = client.get("/runs/run-api")
        assert record.status_code == 200
        assert record.json()["repository_name"] == "repository"
        assert client.get("/runs/run-api/steps").json()[0]["agent"] == "analyzer"
        diff = client.get("/runs/run-api/diff")
        assert diff.status_code == 200
        assert diff.headers["content-type"].startswith("text/x-diff")
        assert diff.text == patch
        cancelled = client.post("/runs/run-api/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["cancellation_requested"] is True

        asyncio.run(runs.update_run("run-api", status=RunStatus.COMPLETED))
        assert client.post("/runs/run-api/cancel").status_code == 409
        assert client.get("/runs/missing/steps").status_code == 404
        assert client.get("/runs/missing/diff").status_code == 404
        assert client.post("/runs/missing/cancel").status_code == 404
