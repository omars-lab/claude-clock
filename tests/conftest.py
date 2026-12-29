"""Shared test setup: no test ever touches the real state folder, reads the real repos, runs the real ccusage or reads git's
real identity."""
import pytest

from lametric import history


@pytest.fixture(autouse=True)
def no_real_state_folder(tmp_path, monkeypatch):
    # every test writes its ev= lines and files to a throwaway folder, never the real one
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path / "state-default"))


@pytest.fixture(autouse=True)
def no_real_comment_roots(tmp_path, monkeypatch):
    empty = tmp_path / "no-repos"
    empty.mkdir(exist_ok=True)
    monkeypatch.setenv("CLAUDE_CLOCK_COMMENT_ROOTS", str(empty))
    monkeypatch.setenv("CLAUDE_CLOCK_COMMIT_ROOTS", str(empty))


@pytest.fixture(autouse=True)
def no_real_ccusage_or_git(monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("a test ran the real ccusage or git; pass a fake runner")
    monkeypatch.setattr(history, "run_ccusage", boom)
    monkeypatch.setattr(history, "git_log", boom)
    monkeypatch.setattr(history, "author_email", lambda: "someone@example.com")
