from pathlib import Path
from typing import Any

import httpx
import pytest

from ai_engineer.core.config import Settings
from ai_engineer.core.exceptions import MalformedModelOutput, ProviderError, ProviderUnavailable
from ai_engineer.llm.anthropic_provider import AnthropicProvider
from ai_engineer.llm.base import LLMRequest
from ai_engineer.llm.deterministic_provider import SLICE_PATCH, VALIDATION_PATCH
from ai_engineer.llm.factory import router_factory
from ai_engineer.llm.local_provider import LocalProvider
from ai_engineer.llm.openai_provider import OpenAIProvider
from ai_engineer.repository.git import GitClient


def request() -> LLMRequest:
    return LLMRequest(
        stage="test",
        system_prompt="system",
        user_prompt="user",
        schema_name="result",
        json_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
    )


@pytest.mark.asyncio
async def test_openai_responses_adapter_parses_structured_output() -> None:
    async def handler(incoming: httpx.Request) -> httpx.Response:
        payload: dict[str, Any] = {
            "id": "resp_test",
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": '{"ok": true}'}],
                }
            ],
            "usage": {"input_tokens": 12, "output_tokens": 3},
        }
        assert incoming.url.path == "/v1/responses"
        return httpx.Response(200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OpenAIProvider("gpt-test", api_key="test-key", client=client)
    response = await provider.generate(request())
    await client.aclose()
    assert response.content == {"ok": True}
    assert response.usage.input_tokens == 12


@pytest.mark.asyncio
async def test_openai_provider_fails_closed_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderUnavailable):
        await OpenAIProvider("gpt-test", api_key=None).generate(request())


@pytest.mark.asyncio
async def test_local_provider_rejects_malformed_json() -> None:
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(
            200,
            json={"id": "x", "choices": [{"message": {"content": "not-json"}}]},
        )
    )
    client = httpx.AsyncClient(transport=transport)
    provider = LocalProvider("local", "http://local/v1", client=client)
    with pytest.raises(MalformedModelOutput):
        await provider.generate(request())
    await client.aclose()


@pytest.mark.asyncio
async def test_anthropic_adapter_extracts_forced_tool_result() -> None:
    async def handler(incoming: httpx.Request) -> httpx.Response:
        body = {
            "id": "msg_test",
            "stop_reason": "tool_use",
            "content": [
                {
                    "type": "tool_use",
                    "name": "submit_structured_result",
                    "input": {"ok": True},
                }
            ],
            "usage": {"input_tokens": 8, "output_tokens": 2},
        }
        assert incoming.url.path == "/v1/messages"
        assert incoming.headers["anthropic-version"]
        return httpx.Response(200, json=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = AnthropicProvider("claude-test", api_key="test-key", client=client)
    response = await provider.generate(request())
    await client.aclose()
    assert response.content == {"ok": True}
    assert response.usage.input_tokens + response.usage.output_tokens == 10
    assert response.metadata == {"stop_reason": "tool_use"}


@pytest.mark.asyncio
async def test_anthropic_adapter_handles_unavailable_and_malformed_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ProviderUnavailable):
        await AnthropicProvider("claude-test", api_key=None).generate(request())

    for status_code, error_type in ((429, ProviderError), (200, MalformedModelOutput)):
        payload = {"content": []} if status_code == 200 else {"error": "rate limited"}
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _incoming, code=status_code, body=payload: httpx.Response(code, json=body)
            )
        )
        provider = AnthropicProvider("claude-test", api_key="test-key", client=client)
        with pytest.raises(error_type):
            await provider.generate(request())
        await client.aclose()


def test_model_routes_load_stage_specific_provider(tmp_path: Path) -> None:
    config = tmp_path / "models.yaml"
    config.write_text(
        "models:\n  analyzer:\n    provider: local\n    model: planner-local\n",
        encoding="utf-8",
    )
    settings = Settings(models_config=config, default_provider="openai")
    router = router_factory(settings)("run")
    analyzer = router.for_stage("task_analyzer")
    assert analyzer.name == "local"
    assert analyzer.model == "planner-local"


@pytest.mark.asyncio
async def test_deterministic_demo_patches_apply_in_sequence(tmp_path: Path) -> None:
    target = tmp_path / "src" / "sample_app" / "pagination.py"
    target.parent.mkdir(parents=True)
    target.write_text(
        Path("examples/sample_buggy_repo/src/sample_app/pagination.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    git = GitClient(tmp_path)
    await git.initialize_baseline()
    await git.apply_patch(SLICE_PATCH)
    await git.apply_patch(VALIDATION_PATCH)
    content = target.read_text(encoding="utf-8")
    assert "page must be at least 1" in content
    assert "start + page_size - 1" not in content
