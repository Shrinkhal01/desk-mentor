import shutil
from pathlib import Path

import pytest

TESTS = Path(__file__).parent


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A pretend Mac with DeskDive and Claude. Returns DeskDive's state file."""
    shutil.copy(TESTS / "fake_deskdive.py", tmp_path / "deskdive")
    shutil.copy(TESTS / "fake_claude.py", tmp_path / "claude")
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin:/usr/local/bin")
    state = tmp_path / "state"
    monkeypatch.setenv("FAKE_DESKDIVE", str(state))
    return state
