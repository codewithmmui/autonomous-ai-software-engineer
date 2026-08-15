from pathlib import Path

from ai_engineer.repository.task_parser import parse_task_file


def test_markdown_task_parser(tmp_path: Path) -> None:
    task = tmp_path / "issue.md"
    task.write_text(
        "# Fix login\n\nExpired tokens fail.\n\n"
        "## Acceptance Criteria\n\n- Returns 401\n- Logs no token\n",
        encoding="utf-8",
    )
    title, description, criteria = parse_task_file(task)
    assert title == "Fix login"
    assert "Expired tokens" in description
    assert criteria == ["Returns 401", "Logs no token"]
