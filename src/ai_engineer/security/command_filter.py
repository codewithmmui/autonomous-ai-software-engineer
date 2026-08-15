"""Token-level allowlist for shell-free command execution."""

from __future__ import annotations

import shlex
from collections.abc import Sequence

from ai_engineer.core.exceptions import CommandRejected

DEFAULT_ALLOWED_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("pytest",),
    ("python", "-m", "pytest"),
    ("python", "-m", "ruff"),
    ("python", "-m", "mypy"),
    ("python", "-m", "compileall"),
    ("ruff",),
    ("mypy",),
    ("npm", "test"),
    ("npm", "run", "lint"),
    ("npm", "run", "typecheck"),
    ("npx", "tsc", "--noEmit"),
    ("go", "test"),
    ("go", "vet"),
    ("cargo", "test"),
    ("cargo", "clippy"),
    ("git", "diff"),
    ("git", "status"),
)

SHELL_META = ("|", ";", "&&", "||", ">", "<", "`", "$(", "\n", "\r")
DANGEROUS_PROGRAMS = {
    "bash",
    "sh",
    "zsh",
    "fish",
    "curl",
    "wget",
    "rm",
    "dd",
    "mkfs",
    "shutdown",
    "reboot",
    "chmod",
    "chown",
    "sudo",
    "ssh",
    "nc",
    "netcat",
}


class CommandFilter:
    def __init__(self, allowed_prefixes: Sequence[Sequence[str]] | None = None) -> None:
        values = allowed_prefixes or DEFAULT_ALLOWED_PREFIXES
        self.allowed_prefixes = tuple(tuple(value) for value in values)

    def parse(self, command: str | Sequence[str]) -> list[str]:
        if isinstance(command, str):
            if any(marker in command for marker in SHELL_META):
                raise CommandRejected("Shell operators and substitutions are not allowed")
            try:
                tokens = shlex.split(command)
            except ValueError as error:
                raise CommandRejected("Command could not be parsed safely") from error
        else:
            tokens = list(command)
            if any(any(marker in token for marker in SHELL_META) for token in tokens):
                raise CommandRejected("Shell operators and substitutions are not allowed")
        if not tokens:
            raise CommandRejected("Empty command rejected")
        executable = tokens[0].rsplit("/", 1)[-1]
        normalized = [executable, *tokens[1:]]
        if executable in DANGEROUS_PROGRAMS:
            raise CommandRejected(f"Dangerous executable rejected: {executable}")
        if not any(tuple(normalized[: len(prefix)]) == prefix for prefix in self.allowed_prefixes):
            raise CommandRejected("Command is outside the configured allowlist")
        return normalized
