"""Real SQLite history, synthetic provider observations. No live actions."""
import json
import sqlite3
from dataclasses import replace
from unittest.mock import patch

import pytest

from task_coordinator.work import plan
from task_coordinator.work_adapter import WorkError
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy, load_policy
from task_coordinator.work_recovery import claim, rearm, reconcile

TARGET = Target("owner/repo", ("docs/",))
POLICY = WorkPolicy((TARGET,), "ready", 1, 1, 30, 120)
ISSUE = {"number": 1, "title": "Plan", "state": "open", "labels": [{"name": "ready"}], "body": "Check"}
KEY = "owner/repo#1"


def test_explicit_retry_upgrades_legacy_journal_and_keeps_audit(tmp_path):
    with sqlite3.connect(tmp_path / "work.sqlite") as db:
        db.execute("CREATE TABLE work_attempts(id INTEGER PRIMARY KEY, issue TEXT NOT NULL UNIQUE, "
                   "target TEXT NOT NULL, state TEXT NOT NULL, started INTEGER NOT NULL, finished INTEGER, "
                   "detail TEXT, artifact TEXT)")
    journal = WorkJournal(tmp_path)
    journal.reserve(KEY, TARGET.repository)
    journal.finish(1, "prepared", "patch", "local.patch")
    journal.review(1, "checked", {"validation": "abc"})
    with journal.session(), patch("task_coordinator.work_recovery.fetch_issue", return_value=ISSUE) as read:
        assert rearm(journal, POLICY, 1) == 2
        assert plan([(TARGET, KEY)], journal) == []
        assert journal.reserve(KEY, TARGET.repository) is None
        with pytest.raises(WorkError, match="superseded"):
            rearm(journal, POLICY, 1)
        with pytest.raises(WorkError, match="policy changed"):
            claim(journal, replace(POLICY, max_active=2), 2)
        read.return_value = dict(ISSUE, body="changed")
        with pytest.raises(WorkError, match="changed"):
            claim(journal, POLICY, 2)
        journal.cancel(2)
        assert rearm(journal, POLICY, 2) == 3
        assert claim(journal, POLICY, 3)[:2] == (TARGET, KEY)
        with pytest.raises(ValueError):
            journal.cancel(3)
        journal.finish(3, "failed", "agent unavailable")
        with pytest.raises(ValueError, match="budget"):
            rearm(journal, POLICY, 3)
    rows = WorkJournal(tmp_path).history()
    assert [r["state"] for r in rows] == ["prepared", "cancelled", "failed"]
    assert rows[0]["artifact"] == "local.patch" and rows[0]["reviews"][0]["evidence"]["validation"] == "abc"
    assert rows[2]["reviews"][0]["evidence"]["previous"] == 2


def test_unknown_requires_consistent_absence_and_explicit_expectation(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve(KEY, TARGET.repository)
    with (journal.session(), patch("task_coordinator.work_recovery.git", return_value=b"") as git,
          patch("task_coordinator.work_recovery.gh", return_value=b"[]") as gh):
        with pytest.raises(ValueError):
            journal.queue_retry(1, {})
        with pytest.raises(WorkError, match="different"):
            reconcile(journal, POLICY, 1, "draft")
        gh.side_effect = WorkError("offline")
        with pytest.raises(WorkError, match="offline"):
            reconcile(journal, POLICY, 1, "absent")
        assert journal.reserve("owner/repo#2", TARGET.repository) is None
        gh.side_effect = None
        assert reconcile(journal, POLICY, 1, "absent") == "no_effect"
        assert journal.reserve(KEY, TARGET.repository) is None
        assert journal.reserve("owner/repo#2", TARGET.repository) == 2
        assert all(c.args[0][0] == "ls-remote" for c in git.call_args_list)
        assert all(c.args[0][0] == "api" and len(c.args[0]) == 2 for c in gh.call_args_list)


def test_reconcile_requires_matching_draft_head(tmp_path):
    journal = WorkJournal(tmp_path)
    journal.reserve(KEY, TARGET.repository)
    branch, sha = "task-coordinator/issue-1", "c" * 40
    root = tmp_path / "attempt-1"
    root.mkdir()
    (root / "intent.json").write_text(json.dumps({"target": TARGET.repository, "issue": 1, "branch": branch,
                                                    "publish": True, "base": "main", "commit_sha": sha}))
    repo = {"full_name": TARGET.repository}
    pr = {"head": {"repo": repo, "ref": branch, "sha": "d" * 40}, "base": {"repo": repo, "ref": "main"},
              "number": 33, "draft": True, "state": "open"}
    with (journal.session(), patch("task_coordinator.work_recovery.git",
                                   return_value=f"{sha}\trefs/heads/{branch}".encode()),
          patch("task_coordinator.work_recovery.gh", return_value=b"[]") as gh):
        with pytest.raises(WorkError, match="Partial"):
            reconcile(journal, POLICY, 1, "absent")
        gh.return_value = json.dumps([pr]).encode()
        with pytest.raises(WorkError, match="does not match"):
            reconcile(journal, POLICY, 1, "draft")
        assert journal.history()[0]["state"] == "unknown"
        pr["head"]["sha"] = sha
        gh.return_value = json.dumps([pr]).encode()
        assert reconcile(journal, POLICY, 1, "draft") == "draft_pr"
        assert journal.history()[0]["artifact"] == "https://github.com/owner/repo/pull/33"


def test_label_requires_explicit_distinct_policy(tmp_path):
    path = tmp_path / "policy.json"
    data = {"ready_label": "ready", "max_active": 1, "max_tickets": 1, "poll_seconds": 30, "timeout_seconds": 120}
    for label in ("READY", "test/path", "", 1, "verified"):
        path.write_text(json.dumps(dict(data, repositories=[{"repository": "owner/repo",
                                                               "allowed_paths": ["docs/"], "verified_label": label}])))
        if label == "verified":
            assert load_policy(path).targets[0].verified_label == label
        else:
            with pytest.raises(ValueError):
                load_policy(path)


def test_cli_rearm_does_not_dispatch_and_retry_is_local_only(tmp_path):
    import argparse

    from task_coordinator.work import add_work_arguments, handle_work
    from task_coordinator.work_adapter import Outcome, input_digest

    parser = argparse.ArgumentParser()
    add_work_arguments(parser.add_subparsers(dest="command"))
    journal = WorkJournal(tmp_path)
    journal.reserve(KEY, TARGET.repository)
    journal.finish(1, "failed", "No effect")
    options = ["--state-dir", str(tmp_path), "--attempt"]
    with (patch("task_coordinator.work.load_policy", return_value=POLICY),
          patch("task_coordinator.work_recovery.fetch_issue", return_value=ISSUE),
          patch("task_coordinator.work.preflight"),
          patch("task_coordinator.work.execute_ticket", return_value=Outcome("prepared", "ok")) as run):
        handle_work(parser.parse_args(["work-rearm", *options, "1"]), parser)
        run.assert_not_called()
        for extra in ([], ["--execute", "--publish"]):
            with pytest.raises(SystemExit):
                parser.parse_args(["work-retry", *options, "2", *extra])
        handle_work(parser.parse_args(["work-retry", *options, "2", "--execute"]), parser)
        run.assert_called_once()
        assert run.call_args.args[-1] is False
        assert run.call_args.kwargs["expected_digest"] == input_digest(ISSUE)
        assert [r["state"] for r in journal.history()] == ["failed", "prepared"]
