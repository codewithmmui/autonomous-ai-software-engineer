from __future__ import annotations

from pathlib import Path

import pytest

from ai_engineer.core.exceptions import PathViolation
from ai_engineer.core.types import ExecutionResult
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.repository.loader import RepositoryLoader
from ai_engineer.repository.search import RepositorySearch
from ai_engineer.sandbox.base import Sandbox
from ai_engineer.security.filesystem_guard import FilesystemGuard
from ai_engineer.storage.database import Database
from ai_engineer.storage.repository import RunRepository
from ai_engineer.tools.base import ToolContext, ToolRegistry
from ai_engineer.tools.file_reader import ListDirectoryTool, ReadFileTool
from ai_engineer.tools.file_writer import WriteFileTool
from ai_engineer.tools.search_tool import SearchRepositoryTool
from ai_engineer.tools.shell_tool import RunCommandTool
from ai_engineer.tools.static_analysis_tool import StaticAnalysisTool, detect_static_commands
from ai_engineer.tools.test_tool import RunTestsTool


class RecordingSandbox(Sandbox):
    name = "recording"

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], int]] = []

    async def execute(self, command: list[str], timeout_seconds: int) -> ExecutionResult:
        self.calls.append((command, timeout_seconds))
        return ExecutionResult(
            command=command,
            exit_code=0,
            stdout="ok",
            sandbox_backend=self.name,
        )

    async def available(self) -> bool:
        return True


async def tool_context(root: Path) -> ToolContext:
    database = Database(root / "runs.db")
    await database.initialize()
    runs = RunRepository(database)
    await runs.create_run("tools", "Tool test", "Exercise tools", root)
    index = RepositoryIndex.build(RepositoryLoader(root))
    return ToolContext(
        run_id="tools",
        workspace=root,
        guard=FilesystemGuard(root),
        sandbox=RecordingSandbox(),
        runs=runs,
        index=index,
    )


@pytest.mark.asyncio
async def test_workspace_tools_are_audited_and_recursively_redacted(tmp_path: Path) -> None:
    fake_key = "sk-" + ("a" * 32)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "service.py").write_text(
        f"def authenticate():\n    return '{fake_key}'\n", encoding="utf-8"
    )
    context = await tool_context(tmp_path)
    registry = ToolRegistry(
        context,
        [ReadFileTool(), ListDirectoryTool(), WriteFileTool(), SearchRepositoryTool()],
    )

    listing = await registry.execute("list_directory", {"path": "."})
    assert any(item["name"] == "src" for item in listing["entries"])
    read = await registry.execute("read_file", {"path": "src/service.py"})
    assert fake_key not in read["content"]
    written = await registry.execute(
        "write_file", {"path": "src/new.py", "content": "enabled = True\n"}
    )
    assert written["bytes_written"] > 0

    for mode in ("text", "symbol", "references", "tests"):
        result = await registry.execute(
            "search_repository", {"query": "authenticate", "mode": mode}
        )
        assert result["mode"] == mode
    calls = await context.runs.tool_calls("tools")
    assert len(calls) == 7
    assert fake_key not in str(calls)


@pytest.mark.asyncio
async def test_execution_tools_preserve_command_evidence(tmp_path: Path) -> None:
    context = await tool_context(tmp_path)
    tools = (RunCommandTool(), RunTestsTool(), StaticAnalysisTool())
    for tool in tools:
        result = await tool.execute(
            {"command": ["python", "-m", "pytest", "-q"], "timeout_seconds": 12}, context
        )
        assert result["exit_code"] == 0
        assert result["sandbox_backend"] == "recording"
    sandbox = context.sandbox
    assert isinstance(sandbox, RecordingSandbox)
    assert sandbox.calls == [(["python", "-m", "pytest", "-q"], 12)] * 3

    for tool in tools:
        with pytest.raises(ValueError, match="list of string tokens"):
            await tool.execute({"command": "pytest"}, context)


def test_static_analysis_detection_and_search_facade(tmp_path: Path) -> None:
    for name in ("pyproject.toml", "package.json", "go.mod", "Cargo.toml"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "service.py").write_text(
        "def authenticate_user():\n    return True\n", encoding="utf-8"
    )
    (tmp_path / "test_service.py").write_text(
        "def test_authenticate_user():\n    assert True\n", encoding="utf-8"
    )
    commands = detect_static_commands(tmp_path)
    assert ["python", "-m", "ruff", "check", "."] in commands
    assert ["npm", "run", "lint"] in commands
    assert ["go", "vet", "./..."] in commands
    assert ["cargo", "clippy", "--", "-D", "warnings"] in commands

    facade = RepositorySearch(RepositoryIndex.build(RepositoryLoader(tmp_path)))
    assert facade.find_symbol("authenticate_user")
    assert facade.find_references("authenticate_user")
    assert facade.search_text("return True")
    assert facade.find_related_tests("authenticate_user")


@pytest.mark.asyncio
async def test_tool_registry_records_failed_calls(tmp_path: Path) -> None:
    context = await tool_context(tmp_path)
    registry = ToolRegistry(context, [ReadFileTool()])
    with pytest.raises(PathViolation):
        await registry.execute("read_file", {"path": "missing.py"})
    assert (await context.runs.tool_calls("tools"))[0]["status"] == "error"
    with pytest.raises(KeyError, match="Unknown tool"):
        await registry.execute("unknown", {})
