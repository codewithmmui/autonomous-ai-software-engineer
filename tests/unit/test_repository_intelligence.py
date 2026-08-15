from pathlib import Path

import pytest

from ai_engineer.repository.context_builder import ContextBuilder
from ai_engineer.repository.dependency_graph import DependencyGraph
from ai_engineer.repository.indexer import RepositoryIndex
from ai_engineer.repository.loader import RepositoryLoader


def make_repository(root: Path) -> None:
    fake_key = "sk-" + ("a" * 32)
    (root / "src").mkdir()
    (root / "tests").mkdir()
    (root / "src" / "auth.py").write_text(
        f"""import jwt

def authenticate_user(token: str) -> bool:
    secret = "{fake_key}"
    return bool(token and secret)
""",
        encoding="utf-8",
    )
    (root / "src" / "service.py").write_text(
        "from src.auth import authenticate_user\n", encoding="utf-8"
    )
    (root / "tests" / "test_auth.py").write_text(
        "from src.auth import authenticate_user\n\n"
        "def test_authenticate_user():\n"
        "    assert authenticate_user('x')\n",
        encoding="utf-8",
    )
    (root / "pyproject.toml").write_text(
        "[project]\nname='fixture'\n[tool.pytest.ini_options]\ntestpaths=['tests']\n",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_loader_detects_language_tests_and_build_system(tmp_path: Path) -> None:
    make_repository(tmp_path)
    loader = RepositoryLoader(tmp_path)
    summary = await loader.summarize()
    assert "Python" in summary.languages
    assert summary.test_frameworks == ["pytest"]
    assert summary.default_test_command == ["python", "-m", "pytest", "-q"]
    assert "pip" in summary.package_managers


def test_loader_skips_binary_and_huge_files(tmp_path: Path) -> None:
    make_repository(tmp_path)
    (tmp_path / "binary.bin").write_bytes(b"\x00\x01")
    (tmp_path / "huge.txt").write_text("x" * 2048, encoding="utf-8")
    paths = {item.path for item in RepositoryLoader(tmp_path, max_file_bytes=1024).files()}
    assert "binary.bin" not in paths
    assert "huge.txt" not in paths


def test_index_search_and_dependency_graph(tmp_path: Path) -> None:
    make_repository(tmp_path)
    loader = RepositoryLoader(tmp_path)
    index = RepositoryIndex.build(loader)
    assert index.find_symbol("authenticate_user")[0].path == "src/auth.py"
    assert index.find_related_tests("authenticate_user")[0].path == "tests/test_auth.py"
    assert index.search_text("jwt")[0].line == 1
    graph = DependencyGraph(index)
    assert "src/auth.py" in graph.neighbors("src/service.py")


def test_context_builder_ranks_tests_and_redacts_secrets(tmp_path: Path) -> None:
    fake_key = "sk-" + ("a" * 32)
    make_repository(tmp_path)
    index = RepositoryIndex.build(RepositoryLoader(tmp_path))
    context = ContextBuilder(index, token_budget=1000).build(
        "authentication token failure", ["authenticate_user works"]
    )
    assert context.estimated_tokens <= 1000
    assert any(item.path == "src/auth.py" for item in context.files)
    combined = "\n".join(item.content for item in context.files)
    assert fake_key not in combined
    assert any(item.redactions for item in context.files)
