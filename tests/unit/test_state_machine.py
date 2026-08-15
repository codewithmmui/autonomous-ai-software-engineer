import pytest

from ai_engineer.core.exceptions import InvalidStateTransition
from ai_engineer.core.types import RunStatus
from ai_engineer.orchestrator.state import RunStateMachine


def test_happy_path_state_transitions() -> None:
    state = RunStateMachine()
    for status in (
        RunStatus.ANALYZING,
        RunStatus.EXPLORING,
        RunStatus.PLANNING,
        RunStatus.EDITING,
        RunStatus.TESTING,
        RunStatus.STATIC_ANALYSIS,
        RunStatus.SECURITY_REVIEW,
        RunStatus.REVIEWING,
        RunStatus.EVALUATING,
        RunStatus.COMPLETED,
    ):
        assert state.transition(status) is status
    assert state.terminal


def test_repair_loop_transitions_are_bounded_by_policy_not_state() -> None:
    state = RunStateMachine(RunStatus.TESTING)
    state.transition(RunStatus.DEBUGGING)
    state.transition(RunStatus.EDITING)
    state.transition(RunStatus.TESTING)
    assert state.status is RunStatus.TESTING


def test_invalid_transition_is_rejected() -> None:
    with pytest.raises(InvalidStateTransition):
        RunStateMachine().transition(RunStatus.EDITING)
