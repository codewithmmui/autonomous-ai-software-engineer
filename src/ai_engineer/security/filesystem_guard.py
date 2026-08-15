"""Resolve every file operation against one workspace root."""

from __future__ import annotations

import os
from pathlib import Path
from typing import ClassVar

from ai_engineer.core.exceptions import PathViolation


class FilesystemGuard:
    PROTECTED_NAMES: ClassVar[frozenset[str]] = frozenset(
        {".env", ".ssh", ".aws", ".config/gcloud"}
    )

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve(strict=True)

    def _resolve(self, value: str | Path) -> Path:
        supplied = Path(value)
        if supplied.is_absolute():
            raise PathViolation("Absolute paths are not allowed")
        if ".." in supplied.parts:
            raise PathViolation("Parent traversal is not allowed")
        candidate = (self.workspace / supplied).resolve(strict=False)
        try:
            common = Path(os.path.commonpath((self.workspace, candidate)))
        except ValueError as error:
            raise PathViolation("Path does not share the workspace root") from error
        if common != self.workspace:
            raise PathViolation("Path escapes the active workspace")
        return candidate

    def _reject_protected(self, candidate: Path) -> None:
        relative = candidate.relative_to(self.workspace).as_posix()
        if relative == ".env" or relative.startswith(".env."):
            raise PathViolation("Environment files are protected")
        for name in self.PROTECTED_NAMES - {".env"}:
            if relative == name or relative.startswith(f"{name}/"):
                raise PathViolation(f"Protected path rejected: {name}")

    def validate_read(self, value: str | Path) -> Path:
        candidate = self._resolve(value)
        self._reject_protected(candidate)
        if not candidate.exists() or not candidate.is_file():
            raise PathViolation("Readable target must be an existing regular file")
        if candidate.is_symlink() and not candidate.resolve().is_relative_to(self.workspace):
            raise PathViolation("Symlink escapes the workspace")
        return candidate

    def validate_write(self, value: str | Path) -> Path:
        candidate = self._resolve(value)
        self._reject_protected(candidate)
        parent = candidate.parent.resolve(strict=False)
        if not parent.is_relative_to(self.workspace):
            raise PathViolation("Write parent escapes the workspace")
        if candidate.exists() and candidate.is_symlink():
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(self.workspace):
                raise PathViolation("Write symlink escapes the workspace")
        return candidate

    def validate_directory(self, value: str | Path = ".") -> Path:
        candidate = self._resolve(value)
        self._reject_protected(candidate)
        if not candidate.exists() or not candidate.is_dir():
            raise PathViolation("Directory target does not exist")
        return candidate
