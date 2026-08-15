from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import PatchReview


class PatchReviewerAgent(StructuredAgent[PatchReview]):
    stage = "patch_reviewer"
    prompt_name = "patch_reviewer.md"
    output_model = PatchReview
