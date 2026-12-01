import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


@pytest.fixture(scope="session")
def cli_module():
    from task_assigninator import core

    return core


@pytest.fixture(autouse=True)
def test_audit_key(monkeypatch, tmp_path):
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "pytest-only-audit-key")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "test-xdg-config"))
