"""Shared prompt loading and structured agent execution."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from ai_engineer.llm.router import ModelGateway
from ai_engineer.security.policy import PromptBoundary

OutputT = TypeVar("OutputT", bound=BaseModel)


class PromptStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root

    def load(self, name: str) -> str:
        if self.root:
            return (self.root / name).read_text(encoding="utf-8")
        project_prompt = Path(__file__).resolve().parents[3] / "prompts" / name
        if project_prompt.exists():
            return project_prompt.read_text(encoding="utf-8")
        package_prompt = resources.files("ai_engineer").joinpath("prompts", name)
        return package_prompt.read_text(encoding="utf-8")


class StructuredAgent(Generic[OutputT]):
    stage: str
    prompt_name: str
    output_model: type[OutputT]

    def __init__(self, gateway: ModelGateway, prompts: PromptStore | None = None) -> None:
        self.gateway = gateway
        self.prompts = prompts or PromptStore()

    async def run(
        self,
        *,
        task: str,
        repository_data: Any,
        tool_output: Any = None,
    ) -> OutputT:
        instructions = self.prompts.load(self.prompt_name)
        prompt = PromptBoundary.build(
            instructions,
            task,
            json.dumps(repository_data, indent=2, default=str),
            json.dumps(tool_output, indent=2, default=str) if tool_output is not None else "",
        )
        return await self.gateway.generate_model(
            self.stage, instructions, prompt, self.output_model
        )
