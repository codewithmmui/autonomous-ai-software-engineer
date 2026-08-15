from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import PatchProposal


class CodeAgent(StructuredAgent[PatchProposal]):
    stage = "coder"
    prompt_name = "coder.md"
    output_model = PatchProposal

    async def repair(
        self, *, task: str, repository_data: object, tool_output: object
    ) -> PatchProposal:
        original = self.stage
        self.stage = "coder_repair"
        try:
            return await self.run(
                task=task, repository_data=repository_data, tool_output=tool_output
            )
        finally:
            self.stage = original
