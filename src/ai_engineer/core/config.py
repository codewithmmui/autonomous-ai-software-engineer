"""Environment-first application configuration with safe defaults."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_engineer.core.types import BudgetLimits


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AI_ENGINEER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    service_name: str = "autonomous-ai-software-engineer"
    log_level: str = "INFO"
    default_provider: str = "openai"
    openai_model: str = "gpt-5"
    anthropic_model: str = "claude-sonnet-4-5"
    reviewer_provider: str | None = None
    local_model: str = "local-model"
    local_base_url: str = "http://127.0.0.1:11434/v1"
    database_url: str = "sqlite:///artifacts/ai-engineer.db"
    artifacts_dir: Path = Path("artifacts/runs")
    repository_root: Path = Path(".")
    models_config: Path = Path("configs/models.yaml")
    sandbox_backend: str = "auto"
    sandbox_image: str = "ai-engineer-sandbox:1.0.0"
    max_concurrent_runs: int = Field(default=2, ge=1, le=32)
    max_file_bytes: int = Field(default=512 * 1024, ge=1024)
    max_files: int = Field(default=10_000, ge=1)
    provider_timeout_seconds: float = Field(default=120, gt=0, le=600)
    max_output_tokens: int = Field(default=12_000, ge=256)
    model_retries: int = Field(default=2, ge=0, le=5)
    budgets: BudgetLimits = Field(default_factory=BudgetLimits)

    @field_validator("sandbox_backend")
    @classmethod
    def supported_backend(cls, value: str) -> str:
        allowed = {"auto", "docker", "macos", "disabled"}
        if value not in allowed:
            raise ValueError(f"sandbox_backend must be one of {sorted(allowed)}")
        return value

    @classmethod
    def from_yaml(cls, path: Path) -> Settings:
        raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        flat: dict[str, Any] = {}
        flat.update(raw.get("service", {}))
        flat.update(raw.get("storage", {}))
        if "budgets" in raw:
            flat["budgets"] = raw["budgets"]
        repository = raw.get("repository", {})
        for key in ("max_file_bytes", "max_files"):
            if key in repository:
                flat[key] = repository[key]
        return cls(**flat)

    @property
    def database_path(self) -> Path:
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            raise ValueError("This build currently supports sqlite:/// URLs for local persistence")
        return Path(self.database_url.removeprefix(prefix))
