"""Temporary worktrees/copies ensure the source repository is never edited in place."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ai_engineer.core.exceptions import RepositoryError
from ai_engineer.repository.git import GitClient


@dataclass(frozen=True)
class IsolatedWorkspace:
    run_id: str
    source: Path
    root: Path
    mode: str


class WorkspaceManager:
    async def create(self, source: Path, run_id: str) -> IsolatedWorkspace:
        source = source.resolve()
        if not source.is_dir():
            raise RepositoryError(f"Source repository does not exist: {source}")
        temp_parent = Path(tempfile.mkdtemp(prefix=f"ai-engineer-{run_id}-"))
        target = temp_parent / "workspace"
        git = GitClient(source)
        if await git.is_repository_root():
            status = await git.status()
            dirty = any(line and not line.startswith("##") for line in status.splitlines())
            if not dirty:
                await git.create_worktree(target)
                return IsolatedWorkspace(run_id, source, target, "git-worktree")
        self._copy_repository(source, target)
        target_git = GitClient(target)
        await target_git.initialize_baseline()
        return IsolatedWorkspace(run_id, source, target, "isolated-copy")

    @staticmethod
    def _copy_repository(source: Path, target: Path) -> None:
        excluded = {".git", ".venv", "node_modules", "artifacts", ".ai-engineer", "__pycache__"}

        def ignore(_directory: str, names: list[str]) -> set[str]:
            return {name for name in names if name in excluded or name.startswith(".env")}

        shutil.copytree(source, target, symlinks=False, ignore=ignore)

    async def cleanup(self, workspace: IsolatedWorkspace) -> None:
        parent = workspace.root.parent
        if not parent.name.startswith(f"ai-engineer-{workspace.run_id}-"):
            raise RepositoryError("Refusing to remove an unrecognized workspace")
        if workspace.mode == "git-worktree":
            await GitClient(workspace.source).remove_worktree(workspace.root)
        if parent.exists():
            shutil.rmtree(parent)
