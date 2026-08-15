"""Fixed-argument Git integration without invoking a command shell."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from ai_engineer.core.exceptions import PatchError, RepositoryError


@dataclass(frozen=True)
class GitResult:
    args: list[str]
    exit_code: int
    stdout: str
    stderr: str


class GitClient:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    async def run(self, *args: str, check: bool = True, input_text: str | None = None) -> GitResult:
        process = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=self.root,
            stdin=asyncio.subprocess.PIPE if input_text is not None else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate(
            input_text.encode("utf-8") if input_text is not None else None
        )
        result = GitResult(
            args=["git", *args],
            exit_code=process.returncode or 0,
            stdout=stdout.decode("utf-8", errors="replace"),
            stderr=stderr.decode("utf-8", errors="replace"),
        )
        if check and result.exit_code != 0:
            raise RepositoryError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result

    async def is_repository(self) -> bool:
        result = await self.run("rev-parse", "--is-inside-work-tree", check=False)
        return result.exit_code == 0 and result.stdout.strip() == "true"

    async def is_repository_root(self) -> bool:
        """Return true only when this client is scoped to the repository root itself."""
        if not await self.is_repository():
            return False
        return await self.root_path() == self.root

    async def root_path(self) -> Path:
        result = await self.run("rev-parse", "--show-toplevel")
        return Path(result.stdout.strip()).resolve()

    async def status(self) -> str:
        return (await self.run("status", "--short", "--branch")).stdout

    async def current_branch(self) -> str | None:
        result = await self.run("branch", "--show-current", check=False)
        return result.stdout.strip() or None

    async def recent_commits(self, count: int = 10) -> list[str]:
        result = await self.run("log", f"-{count}", "--pretty=format:%h %s", check=False)
        return result.stdout.splitlines() if result.exit_code == 0 else []

    async def diff(self, *, staged: bool = False) -> str:
        args = ["diff", "--binary", "--no-ext-diff"]
        if staged:
            args.append("--cached")
        return (await self.run(*args)).stdout

    async def changed_files(self) -> list[str]:
        result = await self.run("diff", "--name-only", "HEAD", check=False)
        return [line for line in result.stdout.splitlines() if line]

    async def apply_patch(self, patch: str) -> None:
        if not patch.strip() or "diff --git " not in patch:
            raise PatchError("A non-empty git-style unified diff is required")
        check_result = await self.run(
            "apply", "--check", "--whitespace=error", "-", check=False, input_text=patch
        )
        if check_result.exit_code != 0:
            raise PatchError(f"Patch validation failed: {check_result.stderr.strip()}")
        apply_result = await self.run(
            "apply", "--whitespace=error", "-", check=False, input_text=patch
        )
        if apply_result.exit_code != 0:
            raise PatchError(f"Patch application failed: {apply_result.stderr.strip()}")

    async def initialize_baseline(self) -> None:
        await self.run("init", "-b", "main")
        await self.run("config", "user.name", "AI Engineer Sandbox")
        await self.run("config", "user.email", "sandbox@localhost")
        await self.run("add", ".")
        await self.run("commit", "-m", "chore: isolated workspace baseline", "--no-gpg-sign")

    async def create_worktree(self, target: Path) -> None:
        await self.run("worktree", "add", "--detach", str(target), "HEAD")

    async def remove_worktree(self, target: Path) -> None:
        await self.run("worktree", "remove", "--force", str(target), check=False)
