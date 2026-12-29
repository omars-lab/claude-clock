"""Tests for the hub comment and artifact counts. Throwaway folders only."""
import json
import time

import pytest

from lametric import activity

NOW = time.mktime((2026, 12, 28, 12, 0, 0, 0, 0, -1))  # noon, local time
TODAY = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 3600))
OLD = "2026-11-01T10:00:00Z"


@pytest.fixture(autouse=True)
def tmp_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CLOCK_STATE", str(tmp_path / "state"))
    return tmp_path


def thread(root, repo, tid, rows):
    d = root / repo / ".page-comments" / "threads"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{tid}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_comments_count_the_owner_only_and_each_thread_once(tmp_path):
    root = tmp_path / "git"
    rows = [{"ev": "thread", "author": "owner", "ts": TODAY},
            {"ev": "reply", "author": "claude", "ts": TODAY},
            {"ev": "reply", "author": "owner", "ts": OLD}]
    thread(root, "hub", "t_1", rows)
    thread(root, "hub-worktree", "t_1", rows[:1])  # a shorter copy of the same thread
    thread(root, "other", "t_2", [{"ev": "thread", "author": "owner", "ts": OLD},
                                  {"ev": "status", "author": "claude", "status": "resolved"}])
    assert activity.scan_comments([root], NOW) == {"mine_today": 1, "mine_total": 3, "open": 1}


def test_comments_are_cached_then_rescanned(tmp_path):
    root = tmp_path / "git"
    thread(root, "hub", "t_1", [{"ev": "thread", "author": "owner", "ts": TODAY}])
    assert activity.comments(NOW, [root])["mine_total"] == 1
    thread(root, "hub", "t_2", [{"ev": "thread", "author": "owner", "ts": TODAY}])
    assert activity.comments(NOW + 60, [root])["mine_total"] == 1  # cached
    assert activity.comments(NOW + activity.COMMENTS_MAX_AGE_SECONDS + 1, [root])["mine_total"] == 2


def test_artifact_creations_are_counted_on_top_of_the_set_total():
    assert activity.artifacts(NOW) is None
    activity.set_artifact_total(141, now=NOW - 60)
    new = {"tool_name": "mcp__claude-artifacts__publish_version", "tool_input": {"title": "x"}}
    assert activity.record_artifact(new, now=NOW) is True
    assert activity.record_artifact({**new, "tool_input": {"slug": "s"}}, now=NOW) is False  # an update
    assert activity.record_artifact({"tool_name": "mcp__claude-artifacts__create_from_type"}, now=NOW)
    assert activity.record_artifact({"tool_name": "Bash"}, now=NOW) is False
    assert activity.artifacts(NOW) == {"total": 143, "today": 2}


def test_a_negative_total_is_refused():
    with pytest.raises(ValueError):
        activity.set_artifact_total(-1)
