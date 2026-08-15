"""Repository ingestion that avoids secrets, binaries, generated trees, and giant files."""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from pathlib import Path

import pathspec

from ai_engineer.core.constants import DEFAULT_MAX_FILE_BYTES
from ai_engineer.core.exceptions import RepositoryError
from ai_engineer.core.types import RepositorySummary
from ai_engineer.repository.git import GitClient

LANGUAGE_BY_SUFFIX = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".h": "C/C++",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".json": "JSON",
    ".md": "Markdown",
    ".sh": "Shell",
}

ALWAYS_EXCLUDED = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "coverage",
    "htmlcov",
    "artifacts",
    ".ai-engineer",
}


@dataclass(frozen=True)
class RepositoryFile:
    path: str
    absolute_path: Path
    size: int
    language: str | None


class RepositoryLoader:
    def __init__(
        self,
        repository: Path,
        *,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        max_files: int = 10_000,
    ) -> None:
        if not repository.exists() or not repository.is_dir():
            raise RepositoryError(f"Repository directory does not exist: {repository}")
        self.requested_root = repository.resolve()
        self.root = self.requested_root
        self.max_file_bytes = max_file_bytes
        self.max_files = max_files
        self.skipped_files = 0
        self._ignore_spec: pathspec.PathSpec | None = None

    async def resolve_root(self) -> Path:
        git = GitClient(self.requested_root)
        # The user-supplied directory is a security boundary. Never widen it to an
        # ancestor Git repository (for example, a project fixture inside a monorepo).
        if await git.is_repository_root():
            self.root = self.requested_root
        return self.root

    def _load_ignore_spec(self) -> pathspec.PathSpec:
        patterns = [f"{name}/" for name in ALWAYS_EXCLUDED]
        patterns.extend([".env", ".env.*", "*.pyc", "*.min.js", "*.map"])
        gitignore = self.root / ".gitignore"
        if gitignore.is_file():
            patterns.extend(gitignore.read_text(encoding="utf-8", errors="replace").splitlines())
        self._ignore_spec = pathspec.PathSpec.from_lines("gitwildmatch", patterns)
        return self._ignore_spec

    def files(self) -> list[RepositoryFile]:
        spec = self._ignore_spec or self._load_ignore_spec()
        selected: list[RepositoryFile] = []
        self.skipped_files = 0
        for candidate in sorted(self.root.rglob("*")):
            if len(selected) >= self.max_files:
                self.skipped_files += 1
                continue
            try:
                relative = candidate.relative_to(self.root).as_posix()
            except ValueError:
                self.skipped_files += 1
                continue
            if spec.match_file(relative) or candidate.is_symlink() or not candidate.is_file():
                if candidate.is_file() or candidate.is_symlink():
                    self.skipped_files += 1
                continue
            try:
                size = candidate.stat().st_size
            except OSError:
                self.skipped_files += 1
                continue
            if size > self.max_file_bytes or self._is_binary(candidate):
                self.skipped_files += 1
                continue
            selected.append(
                RepositoryFile(
                    path=relative,
                    absolute_path=candidate,
                    size=size,
                    language=LANGUAGE_BY_SUFFIX.get(candidate.suffix.lower()),
                )
            )
        return selected

    @staticmethod
    def _is_binary(path: Path) -> bool:
        try:
            sample = path.read_bytes()[:8192]
        except OSError:
            return True
        if b"\x00" in sample:
            return True
        if path.suffix.lower() in LANGUAGE_BY_SUFFIX:
            return False
        mime, _ = mimetypes.guess_type(path.name)
        return bool(
            mime
            and not (mime.startswith("text/") or mime in {"application/json", "application/xml"})
        )

    async def summarize(self) -> RepositorySummary:
        await self.resolve_root()
        files = self.files()
        paths = {item.path for item in files}
        languages = sorted({item.language for item in files if item.language})
        tests = sorted(
            path
            for path in paths
            if path.startswith(("tests/", "test/", "spec/"))
            or Path(path).name.startswith("test_")
            or Path(path).name.endswith(("_test.py", ".test.ts", ".spec.ts", ".test.js"))
        )
        test_frameworks: list[str] = []
        if any(path.endswith(".py") for path in tests):
            test_frameworks.append("pytest")
        if any(path.endswith((".test.ts", ".spec.ts", ".test.js", ".spec.js")) for path in tests):
            test_frameworks.append("javascript-test-runner")
        package_managers = []
        for filename, manager in (
            ("pyproject.toml", "pip"),
            ("uv.lock", "uv"),
            ("poetry.lock", "poetry"),
            ("package-lock.json", "npm"),
            ("pnpm-lock.yaml", "pnpm"),
            ("yarn.lock", "yarn"),
            ("go.mod", "go-modules"),
            ("Cargo.toml", "cargo"),
        ):
            if filename in paths:
                package_managers.append(manager)
        ci_files = sorted(path for path in paths if path.startswith(".github/workflows/"))
        docker_files = sorted(
            path
            for path in paths
            if Path(path).name.startswith("Dockerfile") or path == "docker-compose.yml"
        )
        config_files = sorted(
            path
            for path in paths
            if Path(path).suffix in {".yaml", ".yml", ".toml", ".ini"}
            or Path(path).name in {"package.json", "tox.ini", "setup.cfg"}
        )
        entrypoints = sorted(
            path
            for path in paths
            if Path(path).name in {"main.py", "app.py", "cli.py", "index.ts", "index.js", "main.go"}
        )
        branch: str | None = None
        dirty = False
        commits: list[str] = []
        git = GitClient(self.root)
        if await git.is_repository_root():
            branch = await git.current_branch()
            status = await git.status()
            dirty = any(line and not line.startswith("##") for line in status.splitlines())
            commits = await git.recent_commits()
        return RepositorySummary(
            root_name=self.root.name,
            languages=languages,
            test_frameworks=test_frameworks,
            package_managers=package_managers,
            entrypoints=entrypoints[:20],
            ci_files=ci_files,
            docker_files=docker_files,
            config_files=config_files[:100],
            test_files=tests[:500],
            git_branch=branch,
            git_dirty=dirty,
            recent_commits=commits,
            file_count=len(files),
            skipped_files=self.skipped_files,
            default_test_command=self.detect_test_command(paths),
        )

    @staticmethod
    def detect_test_command(paths: set[str]) -> list[str] | None:
        has_python_config = bool({"pyproject.toml", "pytest.ini", "setup.cfg"}.intersection(paths))
        has_python_tests = any(
            path.startswith("tests/") or Path(path).name.startswith("test_") for path in paths
        )
        if has_python_config and has_python_tests:
            return ["python", "-m", "pytest", "-q"]
        if "package.json" in paths:
            return ["npm", "test", "--", "--runInBand"]
        if "go.mod" in paths:
            return ["go", "test", "./..."]
        if "Cargo.toml" in paths:
            return ["cargo", "test"]
        return None
