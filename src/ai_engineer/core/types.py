"""Validated domain models exchanged between independently testable stages."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


class RunStatus(StrEnum):
    PENDING = "PENDING"
    ANALYZING = "ANALYZING"
    EXPLORING = "EXPLORING"
    PLANNING = "PLANNING"
    EDITING = "EDITING"
    TESTING = "TESTING"
    DEBUGGING = "DEBUGGING"
    STATIC_ANALYSIS = "STATIC_ANALYSIS"
    SECURITY_REVIEW = "SECURITY_REVIEW"
    REVIEWING = "REVIEWING"
    EVALUATING = "EVALUATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class FinalDisposition(StrEnum):
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    NEEDS_CHANGES = "NEEDS_CHANGES"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class AllowedOperations(BaseModel):
    read: bool = True
    write: bool = True
    execute_tests: bool = True
    static_analysis: bool = True
    network: bool = False
    create_pr: bool = False


class TaskSpec(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    acceptance_criteria: list[str] = Field(default_factory=list)
    repository_path: Path
    allowed_operations: AllowedOperations = Field(default_factory=AllowedOperations)
    test_command: list[str] | None = None
    timeout_seconds: int = Field(default=300, ge=1, le=3600)

    @field_validator("test_command")
    @classmethod
    def command_must_not_be_empty(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and not value:
            raise ValueError("test_command must contain at least one token")
        return value


class RepositorySummary(BaseModel):
    root_name: str
    languages: list[str] = Field(default_factory=list)
    test_frameworks: list[str] = Field(default_factory=list)
    package_managers: list[str] = Field(default_factory=list)
    entrypoints: list[str] = Field(default_factory=list)
    ci_files: list[str] = Field(default_factory=list)
    docker_files: list[str] = Field(default_factory=list)
    config_files: list[str] = Field(default_factory=list)
    test_files: list[str] = Field(default_factory=list)
    git_branch: str | None = None
    git_dirty: bool = False
    recent_commits: list[str] = Field(default_factory=list)
    file_count: int = 0
    skipped_files: int = 0
    default_test_command: list[str] | None = None


class SymbolKind(StrEnum):
    FUNCTION = "function"
    CLASS = "class"
    IMPORT = "import"
    TEST = "test"
    CONFIG = "config"


class SymbolRecord(BaseModel):
    name: str
    kind: SymbolKind
    path: str
    line: int
    detail: str | None = None


class SearchHit(BaseModel):
    path: str
    line: int
    text: str
    score: float = 0.0


class ContextFile(BaseModel):
    path: str
    content: str
    score: float
    reasons: list[str]
    estimated_tokens: int
    redactions: int = 0


class ContextBundle(BaseModel):
    files: list[ContextFile] = Field(default_factory=list)
    estimated_tokens: int = 0
    omitted_files: int = 0
    query_terms: list[str] = Field(default_factory=list)


class TaskAnalysis(BaseModel):
    problem_summary: str
    likely_components: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    recommended_tests: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    claim: str
    path: str | None = None
    line: int | None = None
    excerpt: str | None = None


class EvidenceReport(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)
    likely_root_cause: str
    inspected_files: list[str] = Field(default_factory=list)
    related_tests: list[str] = Field(default_factory=list)


class ImplementationPlan(BaseModel):
    hypothesis: str
    files_to_modify: list[str] = Field(default_factory=list)
    files_to_inspect: list[str] = Field(default_factory=list)
    tests_to_run: list[list[str]] = Field(default_factory=list)
    implementation_steps: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "medium"
    rollback_strategy: str = (
        "Discard the isolated workspace; apply no patch to the source repository."
    )


class PatchProposal(BaseModel):
    diff: str
    summary: str
    rationale: str
    criteria_addressed: list[str] = Field(default_factory=list)


class ExecutionResult(BaseModel):
    command: list[str]
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False
    sandbox_backend: str

    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class TestSuiteResult(BaseModel):
    results: list[ExecutionResult] = Field(default_factory=list)
    passed: bool
    summary: str


class DebugDiagnosis(BaseModel):
    likely_root_cause: str
    failure_related_to_patch: bool
    corrective_action: str
    files_to_reinspect: list[str] = Field(default_factory=list)


class SecurityFinding(BaseModel):
    rule_id: str
    severity: Literal["info", "low", "medium", "high", "critical"]
    message: str
    path: str | None = None
    line: int | None = None


class SecurityReview(BaseModel):
    status: Literal["pass", "fail"]
    findings: list[SecurityFinding] = Field(default_factory=list)
    risk: Literal["low", "medium", "high", "critical"] = "low"


class PatchReview(BaseModel):
    correctness: int = Field(ge=0, le=10)
    minimality: int = Field(ge=0, le=10)
    test_quality: int = Field(ge=0, le=10)
    security: int = Field(ge=0, le=10)
    maintainability: int = Field(ge=0, le=10)
    acceptance_criteria: int = Field(ge=0, le=10)
    approved: bool
    findings: list[str] = Field(default_factory=list)

    @property
    def average_score(self) -> float:
        scores = (
            self.correctness,
            self.minimality,
            self.test_quality,
            self.security,
            self.maintainability,
            self.acceptance_criteria,
        )
        return sum(scores) / len(scores)


class CheckResult(BaseModel):
    name: str
    status: Literal["pass", "fail", "skip"]
    detail: str
    required: bool = False


class EvaluationResult(BaseModel):
    score: float = Field(ge=0, le=1)
    disposition: FinalDisposition
    checks: list[CheckResult] = Field(default_factory=list)
    deterministic_gates_passed: bool
    rationale: str


class BudgetLimits(BaseModel):
    max_agent_steps: int = Field(default=30, ge=1)
    max_model_calls: int = Field(default=15, ge=1)
    max_repair_attempts: int = Field(default=3, ge=0)
    max_execution_seconds: int = Field(default=600, ge=1)
    max_context_tokens: int = Field(default=50_000, ge=256)


class UsageSnapshot(BaseModel):
    agent_steps: int = 0
    model_calls: int = 0
    repair_attempts: int = 0
    execution_seconds: float = 0.0
    context_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None


class RunReport(BaseModel):
    run_id: str
    task: str
    root_cause: str
    files_changed: list[str]
    baseline_tests: TestSuiteResult | None = None
    tests: TestSuiteResult | None = None
    static_analysis: TestSuiteResult | None = None
    security_review: SecurityReview
    patch_review: PatchReview
    evaluation: EvaluationResult
    usage: UsageSnapshot
    started_at: datetime
    completed_at: datetime
    repair_attempts: int
    pr_url: str | None = None


class AgentStepRecord(BaseModel):
    run_id: str
    sequence: int
    agent: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: float | None = None
    input_summary: str = ""
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
