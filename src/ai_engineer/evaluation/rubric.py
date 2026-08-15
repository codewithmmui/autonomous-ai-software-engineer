"""Versioned deterministic rubric."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EvaluationRubric:
    ready_threshold: float = 0.78
    tests_weight: float = 0.35
    static_analysis_weight: float = 0.15
    security_weight: float = 0.20
    reviewer_weight: float = 0.20
    minimality_weight: float = 0.10

    def __post_init__(self) -> None:
        total = (
            self.tests_weight
            + self.static_analysis_weight
            + self.security_weight
            + self.reviewer_weight
            + self.minimality_weight
        )
        if abs(total - 1.0) > 1e-9:
            raise ValueError("Evaluation weights must sum to 1.0")
