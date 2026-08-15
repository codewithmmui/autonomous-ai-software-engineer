"""Anthropic Messages API adapter using a forced structured-output tool."""

from __future__ import annotations

import os
from typing import Any

import httpx

from ai_engineer.core.exceptions import MalformedModelOutput, ProviderError, ProviderUnavailable
from ai_engineer.llm.base import LLMRequest, LLMResponse, LLMUsage


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.anthropic.com/v1",
        timeout_seconds: float = 120,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self.api_key:
            raise ProviderUnavailable("ANTHROPIC_API_KEY is not configured")
        payload: dict[str, Any] = {
            "model": self.model,
            "system": request.system_prompt,
            "messages": [{"role": "user", "content": request.user_prompt}],
            "max_tokens": request.max_output_tokens,
            "tools": [
                {
                    "name": "submit_structured_result",
                    "description": "Submit the required validated result.",
                    "input_schema": request.json_schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": "submit_structured_result"},
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout_seconds)
        try:
            response = await client.post(f"{self.base_url}/messages", headers=headers, json=payload)
            if response.status_code in {401, 403}:
                raise ProviderUnavailable(
                    f"Anthropic authentication failed with HTTP {response.status_code}"
                )
            if response.status_code == 429:
                raise ProviderError("Anthropic rate limit reached")
            if response.status_code >= 400:
                raise ProviderError(f"Anthropic request failed with HTTP {response.status_code}")
            body = response.json()
        except httpx.TimeoutException as error:
            raise ProviderError("Anthropic request timed out") from error
        except httpx.HTTPError as error:
            raise ProviderError("Anthropic transport request failed") from error
        finally:
            if owns_client:
                await client.aclose()
        structured = next(
            (
                item.get("input")
                for item in body.get("content", [])
                if item.get("type") == "tool_use" and item.get("name") == "submit_structured_result"
            ),
            None,
        )
        if not isinstance(structured, dict):
            raise MalformedModelOutput("Anthropic response omitted the structured tool result")
        usage = body.get("usage") or {}
        return LLMResponse(
            content=structured,
            provider=self.name,
            model=self.model,
            request_id=body.get("id") or response.headers.get("request-id"),
            usage=LLMUsage(
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
            ),
            metadata={"stop_reason": body.get("stop_reason")},
        )
