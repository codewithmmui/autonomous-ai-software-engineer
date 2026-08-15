"""Fail-closed sandbox selection."""

from pathlib import Path

from ai_engineer.core.exceptions import SandboxUnavailable
from ai_engineer.sandbox.base import Sandbox
from ai_engineer.sandbox.docker import DockerSandbox
from ai_engineer.sandbox.macos import MacOSSandbox


class SandboxFactory:
    def __init__(self, backend: str = "auto", image: str = "ai-engineer-sandbox:1.0.0") -> None:
        self.backend = backend
        self.image = image

    async def create(self, workspace: Path) -> Sandbox:
        if self.backend in {"auto", "docker"}:
            docker = DockerSandbox(workspace, self.image)
            if await docker.available():
                return docker
            if self.backend == "docker":
                raise SandboxUnavailable("Docker was required but is unavailable")
        if self.backend in {"auto", "macos"}:
            macos = MacOSSandbox(workspace)
            if await macos.available():
                return macos
            if self.backend == "macos":
                raise SandboxUnavailable("macOS sandbox-exec was required but is unavailable")
        raise SandboxUnavailable(
            "No isolated execution backend is available; install Docker or run on macOS "
            "with sandbox-exec"
        )

    async def available_backend(self, workspace: Path) -> str | None:
        try:
            return (await self.create(workspace)).name
        except SandboxUnavailable:
            return None
