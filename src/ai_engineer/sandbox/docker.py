"""Hardened Docker sandbox with no network or host credential mounts."""

from __future__ import annotations

import asyncio
import os
import shutil
import time
from pathlib import Path

from ai_engineer.core.exceptions import SandboxTimeout, SandboxUnavailable
from ai_engineer.core.types import ExecutionResult
from ai_engineer.sandbox.limits import ResourceLimits
from ai_engineer.security.command_filter import CommandFilter


class DockerSandbox:
    name = "docker"

    def __init__(
        self,
        workspace: Path,
        image: str,
        *,
        limits: ResourceLimits | None = None,
        command_filter: CommandFilter | None = None,
    ) -> None:
        self.workspace = workspace.resolve()
        self.image = image
        self.limits = limits or ResourceLimits()
        self.command_filter = command_filter or CommandFilter()

    async def available(self) -> bool:
        if shutil.which("docker") is None:
            return False
        process = await asyncio.create_subprocess_exec(
            "docker", "info", stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        return await process.wait() == 0

    async def execute(self, command: list[str], timeout_seconds: int) -> ExecutionResult:
        if not await self.available():
            raise SandboxUnavailable("Docker daemon is unavailable")
        safe_command = self.command_filter.parse(command)
        args = self._container_arguments(safe_command)
        started = time.monotonic()
        process = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
        except TimeoutError as error:
            process.kill()
            await process.wait()
            raise SandboxTimeout(f"Command exceeded {timeout_seconds}s") from error
        return ExecutionResult(
            command=safe_command,
            exit_code=process.returncode or 0,
            stdout=stdout[-self.limits.output_bytes :].decode("utf-8", errors="replace"),
            stderr=stderr[-self.limits.output_bytes :].decode("utf-8", errors="replace"),
            duration_seconds=time.monotonic() - started,
            sandbox_backend=self.name,
        )

    def _container_arguments(self, safe_command: list[str]) -> list[str]:
        return [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            f"--user={os.getuid()}:{os.getgid()}",
            "--cpus=1.0",
            f"--memory={self.limits.memory_mb}m",
            f"--pids-limit={self.limits.process_count}",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=128m",
            "--mount",
            f"type=bind,source={self.workspace},target=/workspace",
            "--workdir=/workspace",
            "--env=HOME=/tmp/home",
            "--env=PYTHONDONTWRITEBYTECODE=1",
            self.image,
            *safe_command,
        ]
