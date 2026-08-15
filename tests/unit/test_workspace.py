import subprocess
from pathlib import Path

import pytest

from ai_engineer.repository.git import GitClient
from ai_engineer.sandbox.workspace import WorkspaceManager


def initialize_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    (path / "app.py").write_text("value = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=path, check=True, capture_output=True)


@pytest.mark.asyncio
async def test_isolated_worktree_does_not_modify_source(tmp_path: Path) -> None:
    initialize_repo(tmp_path)
    manager = WorkspaceManager()
    workspace = await manager.create(tmp_path, "abc123")
    assert workspace.mode == "git-worktree"
    (workspace.root / "app.py").write_text("value = 2\n", encoding="utf-8")
    assert (tmp_path / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    assert "value = 2" in await GitClient(workspace.root).diff()
    await manager.cleanup(workspace)
    assert not workspace.root.exists()


@pytest.mark.asyncio
async def test_dirty_repository_uses_copy_and_preserves_change(tmp_path: Path) -> None:
    initialize_repo(tmp_path)
    (tmp_path / "app.py").write_text("value = 3\n", encoding="utf-8")
    manager = WorkspaceManager()
    workspace = await manager.create(tmp_path, "dirty123")
    assert workspace.mode == "isolated-copy"
    assert (workspace.root / "app.py").read_text(encoding="utf-8") == "value = 3\n"
    await manager.cleanup(workspace)


@pytest.mark.asyncio
async def test_nested_project_never_expands_to_parent_git_repository(tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    nested = outer / "packages" / "service"
    nested.mkdir(parents=True)
    (outer / "parent-only.txt").write_text("outside requested scope\n", encoding="utf-8")
    (nested / "pyproject.toml").write_text("[project]\nname='service'\n", encoding="utf-8")
    await GitClient(outer).initialize_baseline()

    workspace = await WorkspaceManager().create(nested, "nested123")
    assert workspace.mode == "isolated-copy"
    assert (workspace.root / "pyproject.toml").is_file()
    assert not (workspace.root / "parent-only.txt").exists()
    await WorkspaceManager().cleanup(workspace)
