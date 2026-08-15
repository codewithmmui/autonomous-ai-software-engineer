"""Health, readiness, and Prometheus endpoints."""

from fastapi import APIRouter, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ai_engineer.api.dependencies import AppContainer
from ai_engineer.api.schemas import HealthResponse
from ai_engineer.core.constants import VERSION
from ai_engineer.sandbox.factory import SandboxFactory

router = APIRouter(tags=["operations"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version=VERSION)


@router.get("/ready", response_model=HealthResponse)
async def ready(request: Request, response: Response) -> HealthResponse:
    container: AppContainer = request.app.state.container
    database_ok = await container.database.ping()
    sandbox_factory = SandboxFactory(
        container.settings.sandbox_backend, container.settings.sandbox_image
    )
    container.settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    backend = await sandbox_factory.available_backend(container.settings.artifacts_dir.resolve())
    ready_status = database_ok and backend is not None
    if not ready_status:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ready" if ready_status else "not_ready",
        version=VERSION,
        database="ok" if database_ok else "unavailable",
        sandbox=backend or "unavailable",
    )


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
