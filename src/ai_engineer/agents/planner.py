from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import ImplementationPlan


class PlannerAgent(StructuredAgent[ImplementationPlan]):
    stage = "planner"
    prompt_name = "planner.md"
    output_model = ImplementationPlan
