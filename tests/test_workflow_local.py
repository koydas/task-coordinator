"""Local Git and pytest with synthetic issue reads and a fake isolated worker."""

import argparse
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from task_coordinator import work, work_adapter, work_recovery, work_review
from task_coordinator.local_dashboard import page
from task_coordinator.specification import check_spec
from task_coordinator.work_adapter import WorkError
from task_coordinator.work_dashboard import render_work
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import load_policy
from task_coordinator.workflow import load_workflow

CONFIG = Path(__file__).resolve().parents[1] / "config"
PROFILE = CONFIG / "workflow.example.yaml"
BASE_POLICY = load_policy(CONFIG / "work.example.yaml")
POLICY = replace(BASE_POLICY, targets=tuple(replace(t, verified_label="verified") for t in BASE_POLICY.targets))
REPO = POLICY.targets[0].repository
ITEM = {
    "number": 7,
    "title": "Local",
    "state": "open",
    "labels": [{"name": "ai-ready"}],
    "body": "## Goal\nDocument this.\n## Acceptance criteria\n- [ ] Include a link.",
}


def options(root, *flags):
    parser = argparse.ArgumentParser()
    work.add_work_arguments(parser.add_subparsers(dest="command"))
    return parser.parse_args(
        [
            "work-prepare",
            "--issue",
            REPO + "#7",
            "--config",
            str(CONFIG / "work.example.yaml"),
            "--workflow",
            str(PROFILE),
            "--state-dir",
            str(root),
            *flags,
        ]
    )


@pytest.mark.parametrize(
    "body",
    [
        "## Goal\ntext",
        "## Goal\nx\n## Acceptance criteria\n- [ ]",
        "## Goal\nx\n~~~\n## Acceptance criteria\ny\n~~~",
        "## Goal\nx\n## Acceptance criteria\n> quote",
        ITEM["body"] + "\n## goal\nx",
    ],
)
def test_specification_gate(body):
    profile = load_workflow(PROFILE, POLICY)[REPO]
    with pytest.raises(WorkError):
        check_spec(dict(ITEM, body=body), profile, POLICY)


def test_admission(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        options(tmp_path)
    with pytest.raises(SystemExit):
        options(tmp_path, "--execute", "--publish")
    args = options(tmp_path, "--execute")
    monkeypatch.setattr(work, "preflight", lambda *a: pytest.fail("started worker preflight"))
    monkeypatch.setattr(work, "fetch_issue", lambda *a: dict(ITEM, body="missing sections"))
    with pytest.raises(WorkError, match="sections"):
        work.prepare_command(args, tmp_path)
    assert not WorkJournal(tmp_path).history()
    args.issue = "other/demo#7"
    with pytest.raises(WorkError, match="bound profile"):
        work.prepare_command(args, tmp_path)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    def clone(args, cwd):
        if args[0] != "clone":
            return git(args, cwd)
        repo = Path(args[-1])
        repo.mkdir()

        def local(*cmd):
            subprocess.run(["git", *cmd], cwd=repo, check=True)

        local("init", "-q", "-b", "main")
        (repo / "test_demo.py").write_text("def test_ok(): assert True\n")
        local("add", ".")
        local("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")

    def worker(workspace, prompt, trace, timeout, backend):
        (workspace / "README.md").write_text("candidate")
        trace.write_text(
            json.dumps({"type": "result", "subtype": "success", "is_error": False, "permission_denials": []})
        )
        return False

    git = work_adapter.git
    monkeypatch.setattr(work_adapter, "git", clone)
    monkeypatch.setattr(work_adapter, "run_claude", worker)
    monkeypatch.setattr(work_adapter, "publish_draft", lambda *a: pytest.fail("publication"))
    monkeypatch.setattr(work, "preflight", lambda *a: None)
    monkeypatch.setattr(work, "load_policy", lambda path: POLICY)
    for module in (work, work_adapter, work_recovery):
        monkeypatch.setattr(module, "fetch_issue", lambda *a: ITEM)
    args = options(tmp_path, "--execute")
    work.prepare_command(args, tmp_path)
    with pytest.raises(WorkError, match="Already attempted"):
        work.prepare_command(args, tmp_path)
    journal = WorkJournal(tmp_path)
    assert journal.history()[0]["state"] == "prepared"
    assert "work-check with --workflow" in page(tmp_path, None)
    return journal


def test_local_cycle(prepared, monkeypatch):
    journal = prepared
    calls = []

    def tip(repo, target, binding, label):
        calls.append(binding["base_sha"])
        return binding["base_sha"]

    monkeypatch.setattr(work_review, "live_tip", tip)

    def verify(policy, workflow):
        return work_review.validate(
            journal, 1, policy, Path(sys.executable), ["test_demo.py"], local=True, workflow=workflow
        )

    with pytest.raises(WorkError, match="require"):
        verify(POLICY, None)
    with pytest.raises(WorkError, match="changed"):
        verify(replace(POLICY, max_tickets=1), PROFILE)
    result = verify(POLICY, PROFILE)
    assert result["counts"] == [1, 1] and len(calls) == 2
    assert "Independent tests · 1 base / 1 candidate" in page(journal.root, None)
    assert "Workflow candidate independently checked" in page(journal.root, None)
    assert "tests (base / patch) 1 / 1" in render_work(journal.history())
    with pytest.raises(WorkError):
        work_recovery.transition(journal, POLICY, 1, result["validation"], "verified")
    with pytest.raises(WorkError):
        work_review.approve(journal, 1, POLICY, result["validation"])
    tips = iter([calls[0], "new"])
    monkeypatch.setattr(work_review, "live_tip", lambda *a: next(tips))
    with pytest.raises(WorkError, match="workflow recheck"):
        verify(POLICY, PROFILE)
    assert journal.history()[0]["reviews"][-1]["phase"] == "validation_failed"


def test_workflow_retry_and_restart(prepared, monkeypatch):
    journal = prepared
    with journal.session():
        with pytest.raises(WorkError, match="require"):
            work_recovery.rearm(journal, POLICY, 1)
        attempt = work_recovery.rearm(journal, POLICY, 1, PROFILE)
        with pytest.raises(WorkError, match="require"):
            work_recovery.claim(journal, POLICY, attempt)
        monkeypatch.setattr(work_recovery, "fetch_issue", lambda *a: dict(ITEM, title="changed"))
        with pytest.raises(WorkError, match="changed"):
            work_recovery.claim(journal, POLICY, attempt, PROFILE)
        monkeypatch.setattr(work_recovery, "fetch_issue", lambda *a: ITEM)
        work_recovery.claim(journal, POLICY, attempt, PROFILE)
    with WorkJournal(journal.root).session():
        assert journal.history()[-1]["state"] == "unknown"
        assert journal.reserve(REPO + "#9", REPO) is None


def test_issue_changes_before_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(work, "fetch_issue", lambda *a: ITEM)
    monkeypatch.setattr(work, "preflight", lambda *a: None)
    monkeypatch.setattr(work_adapter, "fetch_issue", lambda *a: dict(ITEM, title="changed"))
    monkeypatch.setattr(work_adapter, "git", lambda *a: pytest.fail("unexpected clone"))
    with pytest.raises(WorkError, match="No prepared"):
        work.prepare_command(options(tmp_path, "--execute"), tmp_path)
    assert WorkJournal(tmp_path).history()[0]["state"] == "failed"


def test_profile_change_and_interrupted_check(prepared, monkeypatch):
    root = prepared.root
    profile = root / "changed.yaml"
    profile.write_text(PROFILE.read_text().replace("required_tags: []", "required_tags: [another]"))
    with pytest.raises(WorkError, match="changed"):
        work_review.validate(prepared, 1, POLICY, Path(sys.executable), ["test_demo.py"], local=True, workflow=profile)
    with prepared.session():
        prepared.review(1, "validating", {})
    with WorkJournal(root).session():
        assert prepared.history()[0]["reviews"][-1]["phase"] == "interrupted"
    monkeypatch.setattr(work_review, "live_tip", lambda *a: "different")
    monkeypatch.setattr(work_review, "run_suite", lambda *a: pytest.fail("started tests"))
    with pytest.raises(WorkError, match="workflow inputs"):
        work_review.validate(prepared, 1, POLICY, Path(sys.executable), ["test_demo.py"], local=True, workflow=PROFILE)


def test_same_number_in_two_repositories(prepared):
    args = options(prepared.root, "--execute")
    args.issue = POLICY.targets[1].repository + "#7"
    work.prepare_command(args, prepared.root)
    rows = prepared.history()
    assert [r["issue"] for r in rows] == [REPO + "#7", args.issue]
    assert rows[0]["artifact"] != rows[1]["artifact"]
    html = page(prepared.root, None)
    assert html.count("Profile · development-reference") == 2
    assert all(row["issue"] in html for row in rows)
