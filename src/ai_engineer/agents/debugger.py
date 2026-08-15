from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import DebugDiagnosis


class DebuggingAgent(StructuredAgent[DebugDiagnosis]):
    stage = "debugger"
    prompt_name = "debugger.md"
    output_model = DebugDiagnosis
