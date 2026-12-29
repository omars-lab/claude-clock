"""Camera tests: every test draws its own images from a fixed seed; nothing touches the real state folder."""
import pytest


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path / "state"))
    return tmp_path / "state"
