from ai_engineer.agents.base import StructuredAgent
from ai_engineer.core.types import TaskAnalysis


class TaskAnalyzerAgent(StructuredAgent[TaskAnalysis]):
    stage = "task_analyzer"
    prompt_name = "task_analyzer.md"
    output_model = TaskAnalysis
