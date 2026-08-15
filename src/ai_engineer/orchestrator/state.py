"""Explicit state transitions for every run."""

from __future__ import annotations

from dataclasses import dataclass

from ai_engineer.core.exceptions import InvalidStateTransition
from ai_engineer.core.types import RunStatus

TRANSITIONS: dict[RunStatus, set[RunStatus]] = {
    RunStatus.PENDING: {RunStatus.ANALYZING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.ANALYZING: {RunStatus.EXPLORING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.EXPLORING: {RunStatus.PLANNING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.PLANNING: {
        RunStatus.EDITING,
        RunStatus.TESTING,
        RunStatus.CANCELLED,
        RunStatus.FAILED,
    },
    RunStatus.EDITING: {
        RunStatus.TESTING,
        RunStatus.SECURITY_REVIEW,
        RunStatus.CANCELLED,
        RunStatus.FAILED,
    },
    RunStatus.TESTING: {
        RunStatus.DEBUGGING,
        RunStatus.EDITING,
        RunStatus.STATIC_ANALYSIS,
        RunStatus.SECURITY_REVIEW,
        RunStatus.CANCELLED,
        RunStatus.FAILED,
    },
    RunStatus.DEBUGGING: {RunStatus.EDITING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.STATIC_ANALYSIS: {
        RunStatus.SECURITY_REVIEW,
        RunStatus.CANCELLED,
        RunStatus.FAILED,
    },
    RunStatus.SECURITY_REVIEW: {RunStatus.REVIEWING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.REVIEWING: {RunStatus.EVALUATING, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.EVALUATING: {RunStatus.COMPLETED, RunStatus.CANCELLED, RunStatus.FAILED},
    RunStatus.COMPLETED: set(),
    RunStatus.FAILED: set(),
    RunStatus.CANCELLED: set(),
}


@dataclass
class RunStateMachine:
    status: RunStatus = RunStatus.PENDING

    def transition(self, target: RunStatus) -> RunStatus:
        if target not in TRANSITIONS[self.status]:
            raise InvalidStateTransition(f"Cannot transition from {self.status} to {target}")
        self.status = target
        return self.status

    @property
    def terminal(self) -> bool:
        return not TRANSITIONS[self.status]
