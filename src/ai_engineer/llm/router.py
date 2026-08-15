"""Stage routing, retries, validation, usage accounting, and metadata persistence."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Mapping
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ai_engineer.core.exceptions import BudgetExceeded, MalformedModelOutput, ProviderError
from ai_engineer.core.types import BudgetLimits, UsageSnapshot
from ai_engineer.llm.base import LLMProvider, LLMRequest
from ai_engineer.monitoring.metrics import LLM_REQUESTS, TOKENS_USED
from ai_engineer.storage.repository import RunRepository

OutputT = TypeVar("OutputT", bound=BaseModel)


class ProviderRouter:
    def __init__(
        self,
        providers: Mapping[str, LLMProvider],
        *,
        stage_routes: Mapping[str, str] | None = None,
        default_provider: str,
    ) -> None:
        self.providers = dict(providers)
        self.stage_routes = dict(stage_routes or {})
        self.default_provider = default_provider

    def for_stage(self, stage: str) -> LLMProvider:
        name = self.stage_routes.get(stage, self.default_provider)
        if name not in self.providers:
            raise ProviderError(f"Provider '{name}' is not configured for stage '{stage}'")
        return self.providers[name]


class ModelGateway:
    def __init__(
        self,
        run_id: str,
        router: ProviderRouter,
        runs: RunRepository,
        usage: UsageSnapshot,
        budgets: BudgetLimits,
        *,
        max_output_tokens: int = 12_000,
        retries: int = 2,
    ) -> None:
        self.run_id = run_id
        self.router = router
        self.runs = runs
        self.usage = usage
        self.budgets = budgets
        self.max_output_tokens = max_output_tokens
        self.retries = retries

    async def generate_model(
        self,
        stage: str,
        system_prompt: str,
        user_prompt: str,
        output_model: type[OutputT],
    ) -> OutputT:
        last_error: ProviderError | None = None
        for attempt in range(self.retries + 1):
            if self.usage.model_calls >= self.budgets.max_model_calls:
                raise BudgetExceeded("Maximum model calls exceeded")
            provider = self.router.for_stage(stage)
            request = LLMRequest(
                stage=stage,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name=output_model.__name__.casefold(),
                json_schema=output_model.model_json_schema(),
                max_output_tokens=self.max_output_tokens,
            )
            request_hash = hashlib.sha256(
                f"{stage}\0{system_prompt}\0{user_prompt}".encode()
            ).hexdigest()
            started = time.monotonic()
            status = "success"
            self.usage.model_calls += 1
            try:
                response = await provider.generate(request)
                try:
                    value = output_model.model_validate(response.content)
                except ValidationError as error:
                    raise MalformedModelOutput(
                        f"Structured response failed {output_model.__name__} validation"
                    ) from error
                self.usage.input_tokens += response.usage.input_tokens
                self.usage.output_tokens += response.usage.output_tokens
                if response.usage.estimated_cost_usd is not None:
                    previous = self.usage.estimated_cost_usd or 0
                    self.usage.estimated_cost_usd = previous + response.usage.estimated_cost_usd
                TOKENS_USED.labels(direction="input").inc(response.usage.input_tokens)
                TOKENS_USED.labels(direction="output").inc(response.usage.output_tokens)
                await self.runs.add_model_call(
                    self.run_id,
                    stage,
                    response.provider,
                    response.model,
                    request_hash,
                    {
                        "request_id": response.request_id,
                        **response.metadata,
                        "attempt": attempt + 1,
                    },
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                    (time.monotonic() - started) * 1000,
                    status,
                )
                LLM_REQUESTS.labels(provider=response.provider, stage=stage).inc()
                return value
            except ProviderError as error:
                status = "error"
                last_error = error
                await self.runs.add_model_call(
                    self.run_id,
                    stage,
                    provider.name,
                    provider.model,
                    request_hash,
                    {"error_type": type(error).__name__, "attempt": attempt + 1},
                    0,
                    0,
                    (time.monotonic() - started) * 1000,
                    status,
                )
                LLM_REQUESTS.labels(provider=provider.name, stage=stage).inc()
                if attempt < self.retries:
                    await asyncio.sleep(2**attempt)
        assert last_error is not None
        raise last_error
