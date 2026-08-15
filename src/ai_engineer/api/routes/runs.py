"""Run submission, evidence lookup, diff retrieval, and cancellation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from ai_engineer.api.dependencies import AppContainer
from ai_engineer.api.schemas import AcceptedRun, CancelResponse, RunCreateRequest, RunResponse
from ai_engineer.core.exceptions import PathViolation
from ai_engineer.core.types import RunStatus

router = APIRouter(prefix="/runs", tags=["runs"])


def _container(request: Request) -> AppContainer:
    return request.app.state.container  # type: ignore[no-any-return]


@router.post("", response_model=AcceptedRun, status_code=status.HTTP_202_ACCEPTED)
async def create_run(payload: RunCreateRequest, request: Request) -> AcceptedRun:
    try:
        run_id = await _container(request).service.submit(payload)
    except PathViolation as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return AcceptedRun(run_id=run_id)


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(run_id: str, request: Request) -> RunResponse:
    record = await _container(request).runs.get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunResponse(
        run_id=record.run_id,
        title=record.title,
        repository_name=record.repository_name,
        status=record.status,
        disposition=record.disposition,
        error=record.error,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get("/{run_id}/steps")
async def get_steps(run_id: str, request: Request) -> list[dict[str, object]]:
    if await _container(request).runs.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return [step.model_dump(mode="json") for step in await _container(request).runs.steps(run_id)]


@router.get("/{run_id}/diff")
async def get_diff(run_id: str, request: Request) -> Response:
    patch = await _container(request).runs.get_patch(run_id)
    if patch is None:
        raise HTTPException(status_code=404, detail="Diff not available")
    return Response(content=patch, media_type="text/x-diff")


@router.post("/{run_id}/cancel", response_model=CancelResponse)
async def cancel_run(run_id: str, request: Request) -> CancelResponse:
    container = _container(request)
    record = await container.runs.get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if record.status in {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}:
        raise HTTPException(status_code=409, detail="Run is already terminal")
    await container.runs.update_run(run_id, cancelled=True)
    return CancelResponse(run_id=run_id, cancellation_requested=True)
