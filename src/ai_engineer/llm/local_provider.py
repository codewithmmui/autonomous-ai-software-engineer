"""OpenAI-compatible local model adapter."""

from __future__ import annotations

import os
from typing import Any

import httpx

from ai_engineer.core.exceptions import MalformedModelOutput, ProviderError
from ai_engineer.llm.base import LLMRequest, LLMResponse, LLMUsage, parse_json_object


class LocalProvider:
    name = "local"

    def __init__(
        self,
        model: str,
        base_url: str,
        *,
        api_key: str | None = None,
        timeout_seconds: float = 120,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.getenv("LOCAL_LLM_API_KEY", "local")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def generate(self, request: LLMRequest) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "temperature": 0,
            "max_tokens": request.max_output_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "strict": True,
                    "schema": request.json_schema,
                },
            },
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout_seconds)
        try:
            response = await client.post(
                f"{self.base_url}/chat/completions", headers=headers, json=payload
            )
            if response.status_code >= 400:
                raise ProviderError(f"Local provider returned HTTP {response.status_code}")
            body = response.json()
        except httpx.TimeoutException as error:
            raise ProviderError("Local provider timed out") from error
        except httpx.HTTPError as error:
            raise ProviderError("Local provider transport failed") from error
        finally:
            if owns_client:
                await client.aclose()
        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise MalformedModelOutput("Local provider response omitted message content") from error
        usage = body.get("usage") or {}
        return LLMResponse(
            content=parse_json_object(text),
            provider=self.name,
            model=self.model,
            request_id=body.get("id"),
            usage=LLMUsage(
                input_tokens=int(usage.get("prompt_tokens", 0)),
                output_tokens=int(usage.get("completion_tokens", 0)),
            ),
            metadata={"finish_reason": body.get("choices", [{}])[0].get("finish_reason")},
        )
