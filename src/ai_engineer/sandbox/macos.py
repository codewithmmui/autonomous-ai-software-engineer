"""macOS Seatbelt sandbox used when Docker is unavailable on developer machines."""

from __future__ import annotations

import asyncio
import os
import resource
import shutil
import site
import sys
import time
from pathlib import Path

from ai_engineer.core.exceptions import SandboxTimeout, SandboxUnavailable
from ai_engineer.core.types import ExecutionResult
from ai_engineer.sandbox.limits import ResourceLimits
from ai_engineer.security.command_filter import CommandFilter


class MacOSSandbox:
    name = "macos-seatbelt"

    def __init__(
        self,
        workspace: Path,
        *,
        limits: ResourceLimits | None = None,
        command_filter: CommandFilter | None = None,
    ) -> None:
        self.workspace = workspace.resolve()
        self.limits = limits or ResourceLimits()
        self.command_filter = command_filter or CommandFilter()

    async def available(self) -> bool:
        return sys.platform == "darwin" and shutil.which("sandbox-exec") is not None

    @staticmethod
    def _quote(path: Path) -> str:
        return str(path).replace("\\", "\\\\").replace('"', '\\"')

    def _profile(self, temporary: Path) -> str:
        workspace = self._quote(self.workspace)
        temp = self._quote(temporary)
        interpreter_root = self._quote(Path(sys.executable).resolve().parents[1])
        environment_root = self._quote(Path(sys.prefix))
        home_root = self._quote(Path.home().resolve())
        return f"""(version 1)
(deny default)
(allow process*)
(allow sysctl-read)
(allow mach-lookup)
(allow file-read*)
(deny file-read*
  (subpath \"{home_root}\")
  (subpath \"/etc\")
  (subpath \"/private/etc\")
  (subpath \"/private/tmp\")
  (subpath \"/private/var/folders\")
  (subpath \"/private/var/run\"))
(allow file-read-metadata
  (subpath \"/private/var/folders\"))
(allow file-read*
  (subpath \"{interpreter_root}\")
  (subpath \"{environment_root}\")
  (subpath \"{workspace}\")
  (subpath \"{temp}\"))
(allow file-write*
  (literal \"/dev/null\")
  (subpath \"{workspace}\")
  (subpath \"{temp}\"))
(deny network*)
"""

    def _limit_process(self) -> None:
        resource.setrlimit(resource.RLIMIT_CPU, (self.limits.cpu_seconds, self.limits.cpu_seconds))
        # Darwin exposes address-space/RSS limits but rejects lowering them for this
        # process. RLIMIT_NPROC is per login user (not per sandbox) and can abort an
        # otherwise safe child when the developer already has many processes. Seatbelt
        # still constrains filesystem/network and CPU/wall time remain enforced. Docker
        # supplies hard memory and PID isolation for production runs.

    async def execute(self, command: list[str], timeout_seconds: int) -> ExecutionResult:
        if not await self.available():
            raise SandboxUnavailable("macOS sandbox-exec is unavailable")
        safe_command = self.command_filter.parse(command)
        temporary = self.workspace / ".ai-engineer-tmp"
        temporary.mkdir(mode=0o700, exist_ok=True)
        executable_dir = str(Path(sys.executable).parent)
        env = {
            "PATH": os.pathsep.join(
                (executable_dir, "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin")
            ),
            "HOME": str(temporary),
            "TMPDIR": str(temporary),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
            "PYTHONPATH": os.pathsep.join(site.getsitepackages()),
            "VIRTUAL_ENV": str(Path(sys.prefix)),
            "LANG": "C.UTF-8",
        }
        if safe_command[0] in {"python", "pytest", "ruff", "mypy"}:
            module_prefix = ["-m", safe_command[0]] if safe_command[0] != "python" else []
            sandboxed_command = [
                str(Path(sys.executable).resolve()),
                *module_prefix,
                *safe_command[1:],
            ]
        else:
            executable = shutil.which(safe_command[0], path=env["PATH"])
            if executable is None:
                raise SandboxUnavailable(
                    f"Allowlisted executable is unavailable: {safe_command[0]}"
                )
            sandboxed_command = [str(Path(executable).resolve()), *safe_command[1:]]
        args = ["sandbox-exec", "-p", self._profile(temporary), *sandboxed_command]
        started = time.monotonic()
        process = await asyncio.create_subprocess_exec(
            *args,
            cwd=self.workspace,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            preexec_fn=self._limit_process,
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
