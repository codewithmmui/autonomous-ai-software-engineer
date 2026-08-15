"""Provider protocol and common response parsing."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

from pydantic import BaseModel, Field

from ai_engineer.core.exceptions import MalformedModelOutput


class LLMRequest(BaseModel):
    stage: str
    system_prompt: str
    user_prompt: str
    schema_name: str
    json_schema: dict[str, Any]
    max_output_tokens: int = 12_000


class LLMUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None


class LLMResponse(BaseModel):
    content: dict[str, Any]
    provider: str
    model: str
    usage: LLMUsage = Field(default_factory=LLMUsage)
    request_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...


def parse_json_object(text: str) -> dict[str, Any]:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate)
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as first_error:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise MalformedModelOutput(
                "Provider response did not contain a JSON object"
            ) from first_error
        try:
            value = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as error:
            raise MalformedModelOutput("Provider returned malformed JSON") from error
    if not isinstance(value, dict):
        raise MalformedModelOutput("Structured output must be a JSON object")
    return value
