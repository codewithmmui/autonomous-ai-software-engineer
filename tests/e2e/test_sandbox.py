from pathlib import Path

import pytest

from ai_engineer.core.exceptions import SandboxTimeout
from ai_engineer.sandbox.factory import SandboxFactory


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_sandbox_denies_network_and_enforces_timeout(tmp_path: Path) -> None:
    host_secret = tmp_path.parent / "host-secret.txt"
    host_secret.write_text("must-not-be-readable", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_network.py").write_text(
        f"""import socket
from pathlib import Path

def test_network_is_denied():
    with __import__('pytest').raises(OSError):
        socket.create_connection(('127.0.0.1', 9), timeout=0.1)

def test_host_file_outside_workspace_is_denied():
    with __import__('pytest').raises(OSError):
        Path({str(host_secret)!r}).read_text()
""",
        encoding="utf-8",
    )
    sandbox = await SandboxFactory("auto").create(tmp_path)
    result = await sandbox.execute(["python", "-m", "pytest", "-q"], 30)
    assert result.passed, result.stdout + result.stderr
    (tests / "test_hang.py").write_text(
        "def test_hang():\n    while True:\n        pass\n", encoding="utf-8"
    )
    with pytest.raises(SandboxTimeout):
        await sandbox.execute(["python", "-m", "pytest", "-q", "tests/test_hang.py"], 1)
    host_secret.unlink()
