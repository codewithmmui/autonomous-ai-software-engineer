"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ai_engineer.api.dependencies import build_container
from ai_engineer.api.routes.health import router as health_router
from ai_engineer.api.routes.runs import router as runs_router
from ai_engineer.core.config import Settings
from ai_engineer.core.constants import VERSION
from ai_engineer.monitoring.logging import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(container.settings.log_level)
        await container.database.initialize()
        container.startup_complete = True
        application.state.container = container
        yield
        for task in list(container.service.tasks.values()):
            task.cancel()

    application = FastAPI(
        title="Autonomous AI Software Engineer API",
        version=VERSION,
        description="Evidence-driven repository engineering with isolated execution.",
        lifespan=lifespan,
    )
    application.state.container = container
    application.include_router(health_router)
    application.include_router(runs_router)
    return application


app = create_app()
