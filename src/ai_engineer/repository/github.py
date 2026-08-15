"""Explicit opt-in GitHub pull request publishing from an isolated worktree."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from ai_engineer.core.exceptions import RepositoryError
from ai_engineer.repository.git import GitClient


class GitHubPRPublisher:
    async def publish(
        self,
        repository: Path,
        patch: str,
        run_id: str,
        *,
        title: str,
        body: str,
    ) -> str:
        auth = await self._command("gh", "auth", "status", check=False)
        if auth[0] != 0:
            raise RepositoryError("GitHub CLI is not authenticated; run `gh auth login`")
        source = GitClient(repository.resolve())
        if not await source.is_repository_root():
            raise RepositoryError("Pull request mode requires the exact Git repository root")
        branch = f"ai-engineer/run-{run_id[:12]}"
        temp_root = Path(tempfile.mkdtemp(prefix=f"ai-engineer-pr-{run_id}-"))
        workspace = temp_root / "workspace"
        try:
            await source.create_worktree(workspace)
            git = GitClient(workspace)
            await git.run("switch", "-c", branch)
            await git.apply_patch(patch)
            await git.run("add", ".")
            await git.run(
                "commit",
                "-m",
                f"fix: apply autonomous engineering run {run_id[:12]}",
                "--no-gpg-sign",
            )
            await git.run("push", "-u", "origin", branch)
            result = await self._command(
                "gh",
                "pr",
                "create",
                "--head",
                branch,
                "--title",
                title,
                "--body",
                body,
                cwd=workspace,
            )
            url = result[1].strip().splitlines()[-1] if result[1].strip() else ""
            if not url.startswith("https://"):
                raise RepositoryError("GitHub CLI did not return a pull request URL")
            return url
        finally:
            await source.remove_worktree(workspace)
            if temp_root.exists():
                temp_root.rmdir()

    @staticmethod
    async def _command(
        *args: str, check: bool = True, cwd: Path | None = None
    ) -> tuple[int, str, str]:
        process = await asyncio.create_subprocess_exec(
            *args,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        code = process.returncode or 0
        decoded_stdout = stdout.decode("utf-8", errors="replace")
        decoded_stderr = stderr.decode("utf-8", errors="replace")
        if check and code != 0:
            raise RepositoryError(f"{args[0]} operation failed: {decoded_stderr.strip()}")
        return code, decoded_stdout, decoded_stderr


def pull_request_body(summary: str, tests: str, security: str, rollback: str) -> str:
    return f"""## Problem

See the linked autonomous engineering run and task description.

## Root Cause

{summary}

## Changes

The attached commit contains the evidence-reviewed patch produced in an isolated workspace.

## Tests

{tests}

## Risk and Security Review

{security}

## Rollback

{rollback}
"""
