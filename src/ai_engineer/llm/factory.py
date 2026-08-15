"""Construct provider routes from configuration and explicit CLI overrides."""

from __future__ import annotations

from collections.abc import Callable

import yaml

from ai_engineer.core.config import Settings
from ai_engineer.llm.anthropic_provider import AnthropicProvider
from ai_engineer.llm.base import LLMProvider
from ai_engineer.llm.deterministic_provider import DeterministicDemoProvider
from ai_engineer.llm.local_provider import LocalProvider
from ai_engineer.llm.openai_provider import OpenAIProvider
from ai_engineer.llm.router import ProviderRouter


def router_factory(
    settings: Settings, provider_override: str | None = None
) -> Callable[[str], ProviderRouter]:
    """Create fresh provider instances per run so no state leaks across concurrent tasks."""

    def build(_run_id: str) -> ProviderRouter:
        providers: dict[str, LLMProvider] = {}

        def add(provider_name: str, model: str) -> str:
            key = f"{provider_name}:{model}"
            if key in providers:
                return key
            if provider_name == "openai":
                providers[key] = OpenAIProvider(
                    model, timeout_seconds=settings.provider_timeout_seconds
                )
            elif provider_name == "anthropic":
                providers[key] = AnthropicProvider(
                    model, timeout_seconds=settings.provider_timeout_seconds
                )
            elif provider_name == "local":
                providers[key] = LocalProvider(
                    model,
                    settings.local_base_url,
                    timeout_seconds=settings.provider_timeout_seconds,
                )
            elif provider_name == "deterministic":
                providers[key] = DeterministicDemoProvider()
            else:
                raise ValueError(f"Unsupported provider in model routing: {provider_name}")
            return key

        default_name = provider_override or settings.default_provider
        default_model = _default_model(settings, default_name)
        default_key = add(default_name, default_model)
        routes: dict[str, str] = {}
        if provider_override is None:
            for stage, specification in _model_routes(settings).items():
                provider_name = str(specification.get("provider", default_name))
                model = str(specification.get("model", _default_model(settings, provider_name)))
                routes[stage] = add(provider_name, model)
            if "coder" in routes:
                routes["coder_repair"] = routes["coder"]
            if settings.reviewer_provider:
                reviewer_model = _default_model(settings, settings.reviewer_provider)
                routes["patch_reviewer"] = add(settings.reviewer_provider, reviewer_model)
        return ProviderRouter(providers, stage_routes=routes, default_provider=default_key)

    return build


def _default_model(settings: Settings, provider: str) -> str:
    models = {
        "openai": settings.openai_model,
        "anthropic": settings.anthropic_model,
        "local": settings.local_model,
        "deterministic": DeterministicDemoProvider.model,
    }
    if provider not in models:
        raise ValueError(f"Unsupported provider: {provider}")
    return models[provider]


def _model_routes(settings: Settings) -> dict[str, dict[str, object]]:
    if not settings.models_config.is_file():
        return {}
    raw = yaml.safe_load(settings.models_config.read_text(encoding="utf-8")) or {}
    models = raw.get("models", {})
    if not isinstance(models, dict):
        raise ValueError("models configuration must contain a mapping")
    aliases = {
        "analyzer": "task_analyzer",
        "explorer": "repository_explorer",
        "reviewer": "patch_reviewer",
    }
    return {
        aliases.get(str(stage), str(stage)): specification
        for stage, specification in models.items()
        if isinstance(specification, dict)
    }
