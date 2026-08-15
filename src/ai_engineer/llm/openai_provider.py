"""OpenAI Responses API adapter using JSON Schema structured outputs."""

from __future__ import annotations

import os
from typing import Any

import httpx

from ai_engineer.core.exceptions import MalformedModelOutput, ProviderError, ProviderUnavailable
from ai_engineer.llm.base import LLMRequest, LLMResponse, LLMUsage, parse_json_object


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        model: str,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 120,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self.api_key:
            raise ProviderUnavailable("OPENAI_API_KEY is not configured")
        payload: dict[str, Any] = {
            "model": self.model,
            "instructions": request.system_prompt,
            "input": request.user_prompt,
            "max_output_tokens": request.max_output_tokens,
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": request.schema_name,
                    "strict": True,
                    "schema": request.json_schema,
                }
            },
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout_seconds)
        try:
            response = await client.post(
                f"{self.base_url}/responses", headers=headers, json=payload
            )
            if response.status_code in {401, 403}:
                raise ProviderUnavailable(
                    f"OpenAI authentication failed with HTTP {response.status_code}"
                )
            if response.status_code == 429:
                raise ProviderError("OpenAI rate limit reached")
            if response.status_code >= 400:
                raise ProviderError(f"OpenAI request failed with HTTP {response.status_code}")
            body = response.json()
        except httpx.TimeoutException as error:
            raise ProviderError("OpenAI request timed out") from error
        except httpx.HTTPError as error:
            raise ProviderError("OpenAI transport request failed") from error
        finally:
            if owns_client:
                await client.aclose()
        text = self._output_text(body)
        usage = body.get("usage") or {}
        return LLMResponse(
            content=parse_json_object(text),
            provider=self.name,
            model=self.model,
            request_id=body.get("id") or response.headers.get("x-request-id"),
            usage=LLMUsage(
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
            ),
            metadata={"status": body.get("status")},
        )

    @staticmethod
    def _output_text(body: dict[str, Any]) -> str:
        chunks: list[str] = []
        for output in body.get("output", []):
            if output.get("type") != "message":
                continue
            for content in output.get("content", []):
                if content.get("type") == "output_text" and isinstance(content.get("text"), str):
                    chunks.append(content["text"])
                if content.get("type") == "refusal":
                    raise ProviderError("OpenAI model refused the structured request")
        if not chunks:
            raise MalformedModelOutput("OpenAI response contained no output_text item")
        return "".join(chunks)
