"""Central coordinator for evidence-driven, bounded autonomous engineering runs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from ai_engineer.agents.code_agent import CodeAgent
from ai_engineer.agents.debugger import DebuggingAgent
from ai_engineer.agents.evaluator import FinalEvaluatorAgent
from ai_engineer.agents.patch_reviewer import PatchReviewerAgent
from ai_engineer.agents.planner import PlannerAgent
from ai_engineer.agents.repository_explorer import RepositoryExplorerAgent
from ai_engineer.agents.security_reviewer import SecurityReviewerAgent
from ai_engineer.agents.task_analyzer import TaskAnalyzerAgent
from ai_engineer.agents.test_agent import TestAgent
from ai_engineer.core.config import Settings
from ai_engineer.core.exceptions import AIEngineerError, RunCancelled
from ai_engineer.core.types import (
    AgentStepRecord,
    ExecutionResult,
    RunReport,
    RunStatus,
    TaskSpec,
    TestSuiteResult,
    UsageSnapshot,
    utc_now,
)
from ai_engineer.llm.router import ModelGateway, ProviderRouter
from ai_engineer.monitoring.logging import bind_run, get_logger
from ai_engineer.monitoring.metrics import (
    ACTIVE_RUNS,
    REPAIR_ATTEMPTS,
    RUN_DURATION,
    RUNS_COMPLETED,
    RUNS_FAILED,
    RUNS_TOTAL,
    STEP_DURATION,
)
from ai_engineer.orchestrator.artifacts import ArtifactWriter
from ai_engineer.orchestrator.policies import BudgetTracker, PatchPolicy
from ai_engineer.orchestrator.retry import RetryPolicy
from ai_engineer.orchestrator.state import RunStateMachine
from ai_engineer.repository.context_builder import ContextBuilder
from ai_engineer.repository.git import GitClient
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.repository.loader import RepositoryLoader
from ai_engineer.sandbox.factory import SandboxFactory
from ai_engineer.sandbox.workspace import IsolatedWorkspace, WorkspaceManager
from ai_engineer.security.filesystem_guard import FilesystemGuard
from ai_engineer.security.secret_detector import SecretDetector
from ai_engineer.storage.repository import RunRepository
from ai_engineer.tools.base import ToolContext, ToolRegistry
from ai_engineer.tools.file_reader import ListDirectoryTool, ReadFileTool
from ai_engineer.tools.file_writer import WriteFileTool
from ai_engineer.tools.git_tool import GitDiffTool, GitStatusTool
from ai_engineer.tools.search_tool import SearchRepositoryTool
from ai_engineer.tools.shell_tool import RunCommandTool
from ai_engineer.tools.static_analysis_tool import StaticAnalysisTool, detect_static_commands
from ai_engineer.tools.test_tool import RunTestsTool

T = TypeVar("T")


class RunEngine:
    def __init__(
        self,
        settings: Settings,
        runs: RunRepository,
        router_factory: Callable[[str], ProviderRouter],
        *,
        workspace_manager: WorkspaceManager | None = None,
        sandbox_factory: SandboxFactory | None = None,
    ) -> None:
        self.settings = settings
        self.runs = runs
        self.router_factory = router_factory
        self.workspace_manager = workspace_manager or WorkspaceManager()
        self.sandbox_factory = sandbox_factory or SandboxFactory(
            settings.sandbox_backend, settings.sandbox_image
        )
        self.artifacts = ArtifactWriter(settings.artifacts_dir)
        self.log = get_logger(__name__)
        self._repository_locks: dict[Path, asyncio.Lock] = {}

    async def run(
        self,
        task: TaskSpec,
        *,
        run_id: str | None = None,
        dry_run: bool = False,
        capture_baseline: bool = False,
        record_exists: bool = False,
    ) -> RunReport:
        identifier = run_id or uuid.uuid4().hex
        source = task.repository_path.resolve()
        if not record_exists:
            await self.runs.create_run(
                identifier,
                task.title,
                task.description,
                source,
                {"dry_run": dry_run, "capture_baseline": capture_baseline},
            )
        RUNS_TOTAL.inc()
        lock = self._repository_locks.setdefault(source, asyncio.Lock())
        async with lock:
            ACTIVE_RUNS.inc()
            started = time.monotonic()
            try:
                async with asyncio.timeout(self.settings.budgets.max_execution_seconds + 60):
                    report = await self._run_pipeline(
                        identifier, task, dry_run=dry_run, capture_baseline=capture_baseline
                    )
                RUNS_COMPLETED.inc()
                return report
            except TimeoutError as error:
                await self.runs.update_run(
                    identifier, status=RunStatus.FAILED, error="Run wall-clock timeout exceeded"
                )
                RUNS_FAILED.inc()
                raise AIEngineerError("Run wall-clock timeout exceeded") from error
            finally:
                RUN_DURATION.observe(time.monotonic() - started)
                ACTIVE_RUNS.dec()

    async def _run_pipeline(
        self,
        run_id: str,
        task: TaskSpec,
        *,
        dry_run: bool,
        capture_baseline: bool,
    ) -> RunReport:
        bind_run(run_id)
        state = RunStateMachine()
        usage = UsageSnapshot()
        budgets = BudgetTracker(self.settings.budgets, usage)
        retry = RetryPolicy(self.settings.budgets.max_repair_attempts)
        workspace: IsolatedWorkspace | None = None
        started_at = utc_now()
        detector = SecretDetector()
        try:
            workspace = await self.workspace_manager.create(task.repository_path, run_id)
            await self.runs.update_run(run_id, workspace_path=workspace.root)
            sandbox = await self.sandbox_factory.create(workspace.root)
            loader = RepositoryLoader(
                workspace.root,
                max_file_bytes=self.settings.max_file_bytes,
                max_files=self.settings.max_files,
            )
            summary = await loader.summarize()
            index = RepositoryIndex.build(loader)
            context = ContextBuilder(
                index, token_budget=self.settings.budgets.max_context_tokens, detector=detector
            ).build(task.description, task.acceptance_criteria)
            budgets.set_context(context.estimated_tokens)
            tool_context = ToolContext(
                run_id=run_id,
                workspace=workspace.root,
                guard=FilesystemGuard(workspace.root),
                sandbox=sandbox,
                runs=self.runs,
                index=index,
            )
            tools = self._tools(tool_context)
            gateway = ModelGateway(
                run_id,
                self.router_factory(run_id),
                self.runs,
                usage,
                self.settings.budgets,
                max_output_tokens=self.settings.max_output_tokens,
                retries=self.settings.model_retries,
            )
            task_text = self._task_text(task)

            await self._transition(run_id, state, RunStatus.ANALYZING)
            analysis = await self._step(
                run_id,
                budgets,
                "task_analyzer",
                lambda: TaskAnalyzerAgent(gateway).run(
                    task=task_text,
                    repository_data={"repository_summary": summary.model_dump(mode="json")},
                ),
            )
            await self._check_cancelled(run_id)

            await self._transition(run_id, state, RunStatus.EXPLORING)
            exploration = await self._step(
                run_id,
                budgets,
                "repository_explorer",
                lambda: RepositoryExplorerAgent(gateway).explore(
                    task_text,
                    {
                        "analysis": analysis.model_dump(mode="json"),
                        "context": context.model_dump(mode="json"),
                    },
                    tools,
                ),
            )
            await self._check_cancelled(run_id)

            await self._transition(run_id, state, RunStatus.PLANNING)
            plan = await self._step(
                run_id,
                budgets,
                "planner",
                lambda: PlannerAgent(gateway).run(
                    task=task_text,
                    repository_data={
                        "analysis": analysis.model_dump(mode="json"),
                        "evidence": exploration.model_dump(mode="json"),
                        "repository_summary": summary.model_dump(mode="json"),
                    },
                ),
            )
            test_commands = self._test_commands(
                task, summary.default_test_command, plan.tests_to_run
            )
            baseline: TestSuiteResult | None = None
            test_agent = TestAgent()
            if capture_baseline and test_commands and task.allowed_operations.execute_tests:
                await self._transition(run_id, state, RunStatus.TESTING)
                baseline = await self._step(
                    run_id,
                    budgets,
                    "baseline_tests",
                    lambda: test_agent.run(
                        tools, test_commands, timeout_seconds=task.timeout_seconds
                    ),
                )
                await self._persist_suite(run_id, "baseline", baseline, budgets)

            if state.status is RunStatus.PLANNING or state.status is RunStatus.TESTING:
                await self._transition(run_id, state, RunStatus.EDITING)
            proposal = await self._step(
                run_id,
                budgets,
                "code_agent",
                lambda: CodeAgent(gateway).run(
                    task=task_text,
                    repository_data={
                        "plan": plan.model_dump(mode="json"),
                        "evidence": exploration.model_dump(mode="json"),
                        "context": context.model_dump(mode="json"),
                    },
                    tool_output={
                        "baseline_tests": baseline.model_dump(mode="json") if baseline else None
                    },
                ),
            )
            patch_policy = PatchPolicy(workspace.root)
            proposed_files = patch_policy.validate(proposal.diff)
            if dry_run:
                await self._transition(run_id, state, RunStatus.SECURITY_REVIEW)
                security = await self._step(
                    run_id,
                    budgets,
                    "security_reviewer",
                    lambda: SecurityReviewerAgent().run(proposal.diff),
                )
                await self._transition(run_id, state, RunStatus.REVIEWING)
                patch_review = await self._step(
                    run_id,
                    budgets,
                    "patch_reviewer",
                    lambda: PatchReviewerAgent(gateway).run(
                        task=task_text,
                        repository_data={
                            "plan": plan.model_dump(mode="json"),
                            "diff": proposal.diff,
                            "tests": None,
                            "security": security.model_dump(mode="json"),
                            "dry_run": True,
                        },
                    ),
                )
                await self._transition(run_id, state, RunStatus.EVALUATING)
                evaluation = await self._step(
                    run_id,
                    budgets,
                    "final_evaluator",
                    lambda: FinalEvaluatorAgent().run(
                        patch=proposal.diff,
                        tests=None,
                        static_analysis=None,
                        security=security,
                        review=patch_review,
                    ),
                )
                await self.runs.save_patch(
                    run_id,
                    proposal.diff,
                    hashlib.sha256(proposal.diff.encode()).hexdigest(),
                )
                await self.runs.save_evaluation(run_id, evaluation)
                await self._transition(run_id, state, RunStatus.COMPLETED)
                await self.runs.update_run(
                    run_id,
                    disposition=evaluation.disposition,
                    metadata={"sandbox": sandbox.name, "dry_run": True},
                )
                report = RunReport(
                    run_id=run_id,
                    task=task.title,
                    root_cause=exploration.likely_root_cause,
                    files_changed=proposed_files,
                    baseline_tests=baseline,
                    tests=None,
                    static_analysis=None,
                    security_review=security,
                    patch_review=patch_review,
                    evaluation=evaluation,
                    usage=usage,
                    started_at=started_at,
                    completed_at=utc_now(),
                    repair_attempts=0,
                )
                self.artifacts.write(report, proposal.diff, await self.runs.tool_calls(run_id))
                return report
            if not task.allowed_operations.write:
                raise AIEngineerError("Task policy does not allow writes")
            await GitClient(workspace.root).apply_patch(proposal.diff)

            await self._transition(run_id, state, RunStatus.TESTING)
            runnable_commands = test_commands if task.allowed_operations.execute_tests else []
            tests = await self._step(
                run_id,
                budgets,
                "test_agent",
                lambda: test_agent.run(
                    tools, runnable_commands, timeout_seconds=task.timeout_seconds
                ),
            )
            await self._persist_suite(run_id, "tests", tests, budgets)

            code_agent = CodeAgent(gateway)
            while not tests.passed and retry.can_retry:
                await self._check_cancelled(run_id)
                attempt = retry.consume()
                usage.repair_attempts = attempt
                REPAIR_ATTEMPTS.inc()
                await self._transition(run_id, state, RunStatus.DEBUGGING)
                current_diff = await GitClient(workspace.root).diff()
                failure = tests.results[-1].model_dump(mode="json") if tests.results else {}
                debug_repository_data = {
                    "current_diff": current_diff,
                    "evidence": exploration.model_dump(mode="json"),
                    "attempt": attempt,
                }
                debug_tool_output = {"test_failure": failure}
                debug_operation = partial(
                    DebuggingAgent(gateway).run,
                    task=task_text,
                    repository_data=debug_repository_data,
                    tool_output=debug_tool_output,
                )
                diagnosis = await self._step(
                    run_id,
                    budgets,
                    "debugging_agent",
                    debug_operation,
                )
                await self._transition(run_id, state, RunStatus.EDITING)
                refreshed_loader = RepositoryLoader(workspace.root)
                await refreshed_loader.summarize()
                refreshed_index = RepositoryIndex.build(refreshed_loader)
                refreshed_context = ContextBuilder(
                    refreshed_index,
                    token_budget=self.settings.budgets.max_context_tokens,
                    detector=detector,
                ).build(task.description, task.acceptance_criteria)
                repair_repository_data = {
                    "diagnosis": diagnosis.model_dump(mode="json"),
                    "context": refreshed_context.model_dump(mode="json"),
                    "current_diff": current_diff,
                }
                repair_tool_output = {"test_failure": failure, "attempt": attempt}
                repair_operation = partial(
                    code_agent.repair,
                    task=task_text,
                    repository_data=repair_repository_data,
                    tool_output=repair_tool_output,
                )
                repair = await self._step(
                    run_id,
                    budgets,
                    "code_agent_repair",
                    repair_operation,
                )
                patch_policy.validate(repair.diff)
                await GitClient(workspace.root).apply_patch(repair.diff)
                await self._transition(run_id, state, RunStatus.TESTING)
                tests = await self._step(
                    run_id,
                    budgets,
                    "test_agent",
                    lambda: test_agent.run(
                        tools, runnable_commands, timeout_seconds=task.timeout_seconds
                    ),
                )
                await self._persist_suite(run_id, f"repair-{attempt}", tests, budgets)

            static_analysis: TestSuiteResult | None = None
            static_commands = detect_static_commands(workspace.root)
            if task.allowed_operations.static_analysis:
                await self._transition(run_id, state, RunStatus.STATIC_ANALYSIS)
                static_analysis = await self._step(
                    run_id,
                    budgets,
                    "static_analysis",
                    lambda: self._run_static(tools, static_commands, task.timeout_seconds),
                )
                await self._persist_suite(run_id, "static-analysis", static_analysis, budgets)

            await self._transition(run_id, state, RunStatus.SECURITY_REVIEW)
            final_patch = await GitClient(workspace.root).diff()
            files_changed = patch_policy.validate(final_patch)
            security = await self._step(
                run_id,
                budgets,
                "security_reviewer",
                lambda: SecurityReviewerAgent().run(final_patch),
            )

            await self._transition(run_id, state, RunStatus.REVIEWING)
            patch_review = await self._step(
                run_id,
                budgets,
                "patch_reviewer",
                lambda: PatchReviewerAgent(gateway).run(
                    task=task_text,
                    repository_data={
                        "plan": plan.model_dump(mode="json"),
                        "diff": final_patch,
                        "tests": tests.model_dump(mode="json"),
                        "static_analysis": (
                            static_analysis.model_dump(mode="json") if static_analysis else None
                        ),
                        "security": security.model_dump(mode="json"),
                    },
                ),
            )

            await self._transition(run_id, state, RunStatus.EVALUATING)
            evaluation = await self._step(
                run_id,
                budgets,
                "final_evaluator",
                lambda: FinalEvaluatorAgent().run(
                    patch=final_patch,
                    tests=tests,
                    static_analysis=static_analysis,
                    security=security,
                    review=patch_review,
                ),
            )
            await self.runs.save_patch(
                run_id, final_patch, hashlib.sha256(final_patch.encode()).hexdigest()
            )
            await self.runs.save_evaluation(run_id, evaluation)
            await self._transition(run_id, state, RunStatus.COMPLETED)
            await self.runs.update_run(
                run_id, disposition=evaluation.disposition, metadata={"sandbox": sandbox.name}
            )
            report = RunReport(
                run_id=run_id,
                task=task.title,
                root_cause=exploration.likely_root_cause,
                files_changed=files_changed,
                baseline_tests=baseline,
                tests=tests,
                static_analysis=static_analysis,
                security_review=security,
                patch_review=patch_review,
                evaluation=evaluation,
                usage=usage,
                started_at=started_at,
                completed_at=utc_now(),
                repair_attempts=retry.attempts,
            )
            self.artifacts.write(report, final_patch, await self.runs.tool_calls(run_id))
            self.log.info(
                "run_completed",
                run_id=run_id,
                status=evaluation.disposition,
                score=evaluation.score,
            )
            return report
        except RunCancelled:
            if not state.terminal:
                state.transition(RunStatus.CANCELLED)
            await self.runs.update_run(run_id, status=RunStatus.CANCELLED, cancelled=True)
            raise
        except AIEngineerError as error:
            if not state.terminal:
                state.transition(RunStatus.FAILED)
            await self.runs.update_run(run_id, status=RunStatus.FAILED, error=str(error))
            RUNS_FAILED.inc()
            self.log.error(
                "run_failed",
                run_id=run_id,
                status="failed",
                error_type=type(error).__name__,
            )
            raise
        except Exception as error:
            if not state.terminal:
                state.transition(RunStatus.FAILED)
            await self.runs.update_run(
                run_id,
                status=RunStatus.FAILED,
                error=f"Unexpected {type(error).__name__}: {error}",
            )
            RUNS_FAILED.inc()
            self.log.exception(
                "run_failed_unexpected",
                run_id=run_id,
                status="failed",
                error_type=type(error).__name__,
            )
            raise AIEngineerError(f"Unexpected run failure: {type(error).__name__}") from error
        finally:
            if workspace is not None:
                await self.workspace_manager.cleanup(workspace)

    async def _step(
        self,
        run_id: str,
        budgets: BudgetTracker,
        agent: str,
        operation: Callable[[], Awaitable[T]],
    ) -> T:
        sequence = budgets.step()
        started_at = utc_now()
        started = time.monotonic()
        status = "success"
        error_text: str | None = None
        output: Any = None
        bind_run(run_id, agent)
        try:
            result = await operation()
            output = result
            return result
        except (AIEngineerError, ValueError, RuntimeError) as error:
            status = "error"
            error_text = f"{type(error).__name__}: {error}"
            raise
        finally:
            duration_ms = (time.monotonic() - started) * 1000
            STEP_DURATION.labels(stage=agent).observe(duration_ms / 1000)
            serialized = self._serialize_output(output)
            await self.runs.add_step(
                AgentStepRecord(
                    run_id=run_id,
                    sequence=sequence,
                    agent=agent,
                    status=status,
                    started_at=started_at,
                    completed_at=utc_now(),
                    duration_ms=duration_ms,
                    output=serialized,
                    error=error_text,
                )
            )

    async def _transition(self, run_id: str, state: RunStateMachine, target: RunStatus) -> None:
        state.transition(target)
        await self.runs.update_run(run_id, status=target)

    async def _check_cancelled(self, run_id: str) -> None:
        record = await self.runs.get_run(run_id)
        if record and record.cancelled:
            raise RunCancelled("Run cancellation requested")

    async def _persist_suite(
        self,
        run_id: str,
        phase: str,
        suite: TestSuiteResult,
        budgets: BudgetTracker,
    ) -> None:
        for result in suite.results:
            budgets.add_execution(result.duration_seconds)
            await self.runs.add_test_result(run_id, phase, result)

    async def _run_static(
        self, tools: ToolRegistry, commands: list[list[str]], timeout_seconds: int
    ) -> TestSuiteResult:
        if not commands:
            return TestSuiteResult(
                results=[],
                passed=True,
                summary="No applicable static-analysis configuration detected",
            )
        results: list[ExecutionResult] = []
        for command in commands:
            raw = await tools.execute(
                "static_analysis",
                {"command": command, "timeout_seconds": timeout_seconds},
            )
            result = ExecutionResult.model_validate(raw)
            results.append(result)
            if not result.passed:
                break
        return TestSuiteResult(
            results=results,
            passed=all(result.passed for result in results),
            summary=(
                f"{len(results)} static-analysis command(s) passed"
                if all(result.passed for result in results)
                else f"Static analysis failed: {' '.join(results[-1].command)}"
            ),
        )

    def _tools(self, context: ToolContext) -> ToolRegistry:
        return ToolRegistry(
            context,
            [
                ReadFileTool(),
                WriteFileTool(),
                ListDirectoryTool(),
                SearchRepositoryTool(),
                RunCommandTool(),
                RunTestsTool(),
                GitDiffTool(),
                GitStatusTool(),
                StaticAnalysisTool(),
            ],
        )

    @staticmethod
    def _test_commands(
        task: TaskSpec,
        detected: list[str] | None,
        planned: list[list[str]],
    ) -> list[list[str]]:
        broad = task.test_command or detected
        commands = [command for command in planned if command]
        if broad:
            commands.append(broad)
        return list({tuple(command): command for command in commands}.values())

    @staticmethod
    def _task_text(task: TaskSpec) -> str:
        criteria = (
            "\n".join(f"- {item}" for item in task.acceptance_criteria)
            or "- Infer and verify observable behavior."
        )
        return (
            f"Title: {task.title}\nDescription: {task.description}\n"
            f"Acceptance criteria:\n{criteria}"
        )

    @staticmethod
    def _serialize_output(output: Any) -> dict[str, Any]:
        if output is None:
            return {}
        if isinstance(output, BaseModel):
            value = output.model_dump(mode="json")
        elif isinstance(output, dict):
            value = output
        else:
            value = {"summary": str(output)}
        serialized = json.dumps(value, default=str)
        redacted = SecretDetector().redact(serialized[:200_000])[0]
        parsed = json.loads(redacted)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
