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
def prepared(tmp_path, monkeypatch, request):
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
    monkeypatch.setattr(work, "load_policy", lambda path: getattr(request, "param", POLICY))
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


DRAFT_POLICY = replace(POLICY, targets=(replace(POLICY.targets[0], workflow_drafts=True), POLICY.targets[1]))
draft_enabled = pytest.mark.parametrize("prepared", [DRAFT_POLICY], indirect=True)
URL = f"https://github.com/{REPO}/pull/42"


def draft_check(journal, monkeypatch):
    monkeypatch.setattr(work_review, "live_tip", lambda repo, target, binding, label: binding["base_sha"])
    result = work_review.validate(
        journal, 1, DRAFT_POLICY, Path(sys.executable), ["test_demo.py"], local=True, workflow=PROFILE
    )
    assert "Workflow draft awaiting human approval" in page(journal.root, None)
    return result


def remote_stub(journal, monkeypatch):
    from task_coordinator import draft_status

    calls = []
    branch = "task-coordinator/issue-7"
    pr = {
        "number": 42,
        "state": "open",
        "merged": False,
        "draft": True,
        "head": {"repo": {"full_name": REPO}, "ref": branch},
        "base": {"repo": {"full_name": REPO}, "ref": "main"},
    }

    def remote(args, repo):
        calls.append(args)
        if args[0] == "ls-remote":
            base = journal.history()[0]["reviews"][-2]["evidence"]["binding"]["base_sha"]
            return f"{base} refs/heads/main".encode()
        assert args[0] == "push"
        assert args[1] == f"--force-with-lease=refs/heads/{branch}:"
        approval = journal.history()[0]["reviews"][-1]
        assert approval["phase"] == "approved"
        pr["head"]["sha"] = approval["evidence"]["commit"]
        assert args[-1] == f"{pr['head']['sha']}:refs/heads/{branch}"
        return b""

    def github(args, cwd):
        assert args[:2] == ["pr", "create"] and "--draft" in args
        assert "1 passed on the candidate" in args[-1]
        return URL.encode()

    monkeypatch.setattr(
        work_review, "git_identity", lambda repo: ["-c", "user.name=T", "-c", "user.email=t@example.org"]
    )
    monkeypatch.setattr(work_review, "gh", lambda *a: b"main")
    monkeypatch.setattr(work_adapter, "git", remote)
    monkeypatch.setattr(work_adapter, "gh", github)
    monkeypatch.setattr(draft_status, "git", lambda *a: b"")
    monkeypatch.setattr(draft_status, "gh", lambda args, root: b"[]" if "?" in args[-1] else json.dumps(pr))
    return calls, pr


@draft_enabled
def test_workflow_publish_and_observe(prepared, monkeypatch):
    from task_coordinator import draft_status

    evidence = draft_check(prepared, monkeypatch)
    calls, pr = remote_stub(prepared, monkeypatch)
    token = evidence["validation"]
    with pytest.raises(WorkError):
        work_review.approve(prepared, 1, DRAFT_POLICY, token)
    with pytest.raises(WorkError):
        work_review.approve(prepared, 1, DRAFT_POLICY, "wrong", PROFILE)
    assert not calls
    result = work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert result.state == "draft_pr" and result.artifact == URL
    with pytest.raises(WorkError):
        work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert len(calls) == 2
    repo = prepared.root / "attempt-1/trusted"
    commit = pr["head"]["sha"]
    tree, parent = subprocess.check_output(["git", "show", "-s", "--format=%T %P", commit], cwd=repo, text=True).split()
    assert (tree, parent) == (evidence["binding"]["tree"], evidence["binding"]["base_sha"])
    pr["head"]["sha"] = "a" * 40
    pr["draft"] = False
    runs = [
        {"id": 1, "head_sha": "a" * 40, "status": "completed", "conclusion": "success"},
        {"id": 2, "head_sha": "a" * 40, "status": "queued"},
    ]

    def api(args, root):
        if args[-1].endswith("/pulls/42"):
            return json.dumps(pr)
        assert "a" * 40 in args[-1] and "--paginate" in args
        return json.dumps([{"total_count": 2, "check_runs": [run]} for run in runs])

    monkeypatch.setattr(draft_status, "gh", api)
    with prepared.session():
        observation = work_recovery.observe(prepared, DRAFT_POLICY, 1)
    assert observation["state"] == "ready" and not observation["same_commit"]
    assert observation["checks"] == {"success": 1, "pending": 1}
    html = page(prepared.root, None)
    assert URL in html and "Head changed" in html and "pending: 1" in html
    runs.pop()
    with pytest.raises(WorkError, match="Incomplete"):
        work_recovery.observe(prepared, DRAFT_POLICY, 1)
    assert prepared.history()[0]["state"] == "draft_pr"


@draft_enabled
def test_uncertain_workflow_draft_requires_reconciliation(prepared, monkeypatch):
    from task_coordinator import draft_status

    token = draft_check(prepared, monkeypatch)["validation"]
    calls, pr = remote_stub(prepared, monkeypatch)
    monkeypatch.setattr(draft_status, "gh", lambda args, root: b"[]" if "?" in args[-1] else b"{}")
    assert work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE).state == "unknown"
    assert prepared.reserve(REPO + "#8", REPO) is None
    monkeypatch.setattr(
        work_recovery, "git", lambda *a: f"{pr['head']['sha']} refs/heads/task-coordinator/issue-7".encode()
    )
    monkeypatch.setattr(work_recovery, "gh", lambda *a: json.dumps([pr]))
    with prepared.session():
        assert work_recovery.reconcile(prepared, DRAFT_POLICY, 1, "draft") == "draft_pr"
    assert len(calls) == 2 and URL in page(prepared.root, None)


def advance_base(prepared, evidence, monkeypatch):
    repo = prepared.root / "attempt-1/trusted"
    base = evidence["binding"]["base_sha"]
    tip = subprocess.check_output(
        [
            "git",
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@example.org",
            "commit-tree",
            "HEAD^{tree}",
            "-p",
            base,
            "-m",
            "advance",
        ],
        cwd=repo,
        text=True,
    ).strip()
    monkeypatch.setattr(work_review, "live_tip", lambda *a: tip)
    monkeypatch.setattr(work_review, "fetch_tip", lambda *a: None)
    return tip


@draft_enabled
def test_refresh_workflow_and_approve(prepared, monkeypatch):
    evidence = draft_check(prepared, monkeypatch)
    calls, _ = remote_stub(prepared, monkeypatch)
    tip = advance_base(prepared, evidence, monkeypatch)
    with pytest.raises(WorkError, match="Base moved"):
        work_review.approve(prepared, 1, DRAFT_POLICY, evidence["validation"], PROFILE)
    assert not calls
    fresh = work_review.validate(
        prepared, 1, DRAFT_POLICY, Path(sys.executable), ["test_demo.py"], refresh=True, workflow=PROFILE
    )
    assert fresh["binding"]["base_sha"] == tip
    with pytest.raises(WorkError):
        work_review.approve(prepared, 1, DRAFT_POLICY, evidence["validation"], PROFILE)
    assert work_review.approve(prepared, 1, DRAFT_POLICY, fresh["validation"], PROFILE).state == "draft_pr"


@draft_enabled
def test_revoked_permission_blocks_approval(prepared, monkeypatch):
    token = draft_check(prepared, monkeypatch)["validation"]
    calls, _ = remote_stub(prepared, monkeypatch)
    with pytest.raises(WorkError, match="permission"):
        work_review.approve(prepared, 1, POLICY, token, PROFILE)
    assert not calls and prepared.history()[0]["reviews"][-1]["phase"] == "invalidated"


@draft_enabled
def test_existing_branch_prevents_workflow_publication(prepared, monkeypatch):
    from task_coordinator import draft_status

    token = draft_check(prepared, monkeypatch)["validation"]
    calls, _ = remote_stub(prepared, monkeypatch)
    monkeypatch.setattr(draft_status, "git", lambda *a: b"existing branch")
    with pytest.raises(WorkError, match="Existing branch"):
        work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert not calls
    assert prepared.history()[0]["reviews"][-1]["phase"] == "invalidated"


def test_workflow_draft_permission_and_legacy_policy_digest(tmp_path):
    from task_coordinator.work_policy import policy_data

    path = tmp_path / "policy.yaml"
    source = (CONFIG / "work.example.yaml").read_text()
    path.write_text(source.replace("  workflow_drafts: false\n", ""))
    assert load_policy(path) == BASE_POLICY
    assert "workflow_drafts" not in policy_data(BASE_POLICY)["targets"][0]
    path.write_text(source.replace("false", '"true"'))
    with pytest.raises(ValueError, match="boolean"):
        load_policy(path)
    path.write_text(source.replace("false", "true"))
    assert load_policy(path).targets[0].workflow_drafts


def test_local_only_evidence_cannot_be_promoted(prepared, monkeypatch):
    monkeypatch.setattr(work_review, "live_tip", lambda repo, target, binding, label: binding["base_sha"])
    evidence = work_review.validate(
        prepared, 1, POLICY, Path(sys.executable), ["test_demo.py"], local=True, workflow=PROFILE
    )
    with pytest.raises(WorkError, match="latest"):
        work_review.approve(prepared, 1, DRAFT_POLICY, evidence["validation"], PROFILE)
    with pytest.raises(WorkError, match="confirmed workflow draft"):
        work_recovery.observe(prepared, POLICY, 1)


@draft_enabled
def test_late_base_move_keeps_workflow_refreshable(prepared, monkeypatch):
    evidence = draft_check(prepared, monkeypatch)
    remote_stub(prepared, monkeypatch)
    monkeypatch.setattr(work_adapter, "git", lambda *a: b"changed refs/heads/main")
    result = work_review.approve(prepared, 1, DRAFT_POLICY, evidence["validation"], PROFILE)
    assert result.state == "prepared" and result.detail == work_adapter.BASE_MOVED
    with pytest.raises(WorkError, match="latest"):
        work_review.approve(prepared, 1, DRAFT_POLICY, evidence["validation"], PROFILE)
    row = prepared.history()[0]
    assert work_review.snapshot(prepared, row, DRAFT_POLICY)[2] == evidence["binding"]

    tip = advance_base(prepared, evidence, monkeypatch)
    fresh = work_review.validate(
        prepared, 1, DRAFT_POLICY, Path(sys.executable), ["test_demo.py"], refresh=True, workflow=PROFILE
    )
    assert fresh["binding"]["base_sha"] == tip and fresh["validation"] != evidence["validation"]
    assert prepared.history()[0]["reviews"][-1]["phase"] == "draft_checked"


@draft_enabled
@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(work_adapter.CommandError("gh command failed (exit 1)"), id="gh-failure"),
        pytest.param(subprocess.TimeoutExpired("gh", 1), id="timeout"),
        pytest.param(OSError("network down"), id="os-error"),
        pytest.param(json.JSONDecodeError("bad", "", 0), id="bad-json"),
    ],
)
@pytest.mark.parametrize("reader", ["live_tip", "require_absent"])
def test_unreadable_github_keeps_draft_check(prepared, monkeypatch, failure, reader):
    """A failed read is not drift: no remote write, and the good check stays approvable."""
    token = draft_check(prepared, monkeypatch)["validation"]
    calls, _ = remote_stub(prepared, monkeypatch)

    def broken(*args):
        raise failure

    good = getattr(work_review, reader)
    monkeypatch.setattr(work_review, reader, broken)
    with pytest.raises(WorkError, match="Unable to read GitHub"):
        work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert not calls
    row = prepared.history()[0]
    assert row["state"] == "prepared" and row["reviews"][-1]["phase"] == "draft_checked"
    monkeypatch.setattr(work_review, reader, good)
    assert work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE).state == "draft_pr"
    assert len(calls) == 2


@draft_enabled
def test_real_drift_still_invalidates_workflow_check(prepared, monkeypatch):
    token = draft_check(prepared, monkeypatch)["validation"]
    calls, _ = remote_stub(prepared, monkeypatch)

    def moved(*args):
        raise WorkError("Issue changed or readiness revoked")

    monkeypatch.setattr(work_review, "live_tip", moved)
    with pytest.raises(WorkError, match="Issue changed"):
        work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert not calls and prepared.history()[0]["reviews"][-1]["phase"] == "invalidated"


@draft_enabled
@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"draft": False}, id="ready-for-review"),
        pytest.param({"state": "closed"}, id="closed"),
        pytest.param({"state": "closed", "merged": True}, id="merged"),
        pytest.param({"head": {"repo": {"full_name": "other/repo"}, "ref": "task-coordinator/issue-7"}}, id="foreign-head"),
        pytest.param({"base": {"repo": {"full_name": REPO}, "ref": "develop"}}, id="other-base"),
    ],
)
def test_unconfirmed_draft_at_publication_is_unknown(prepared, monkeypatch, change):
    token = draft_check(prepared, monkeypatch)["validation"]
    _, pr = remote_stub(prepared, monkeypatch)
    pr.update(change)
    if "head" in change:
        pr["head"] = dict(change["head"], sha="a" * 40)
    result = work_review.approve(prepared, 1, DRAFT_POLICY, token, PROFILE)
    assert result.state == "unknown" and "reconcile" in result.detail.lower()
    assert prepared.history()[0]["state"] == "unknown"
    assert prepared.reserve(REPO + "#8", REPO) is None


APPROVAL = {"base": "main", "commit": "b" * 40}


def pull(**change):
    pr = {
        "number": 42,
        "state": "open",
        "merged": False,
        "draft": True,
        "head": {"repo": {"full_name": REPO}, "ref": "task-coordinator/issue-7", "sha": "b" * 40},
        "base": {"repo": {"full_name": REPO}, "ref": "main"},
    }
    return dict(pr, **change)


@pytest.mark.parametrize(
    ("url", "response", "message"),
    [
        pytest.param(f"https://github.com/{REPO}/pull/0", None, "Invalid draft URL", id="zero"),
        pytest.param("https://github.com/other/repo/pull/42", None, "Invalid draft URL", id="other-repository"),
        pytest.param(URL + "/files", None, "Invalid draft URL", id="suffix"),
        pytest.param(URL, pull(base={"repo": {"full_name": REPO}, "ref": "develop"}), "Unexpected pull", id="other-base"),
        pytest.param(URL, pull(head={"repo": {"full_name": "fork/repo"}, "ref": "task-coordinator/issue-7", "sha": "b" * 40}),
                     "Unexpected pull", id="foreign-head"),
        pytest.param(URL, pull(base={"repo": {"full_name": "other/repo"}, "ref": "main"}), "Unexpected pull", id="foreign-base"),
        pytest.param(URL, pull(number=43), "Unexpected pull", id="other-number"),
        pytest.param(URL, pull(head={"repo": {"full_name": REPO}, "ref": "task-coordinator/issue-8", "sha": "b" * 40}),
                     "Unexpected pull", id="other-branch"),
        pytest.param(URL, pull(head={"repo": {"full_name": REPO}, "ref": "task-coordinator/issue-7", "sha": "XYZ"}),
                     "Unexpected pull", id="bad-sha"),
        pytest.param(URL, pull(draft="yes"), "Unexpected pull", id="draft-not-bool"),
        pytest.param(URL, pull(state="locked"), "Unexpected pull", id="unknown-state"),
    ],
)
def test_read_pull_rejects_unexpected_identity(monkeypatch, tmp_path, url, response, message):
    from task_coordinator import draft_status

    monkeypatch.setattr(draft_status, "gh", lambda args, root: json.dumps(response))
    with pytest.raises(WorkError, match=message):
        draft_status.read_pull(tmp_path, REPO, 7, url, APPROVAL)


def test_read_pull_states(monkeypatch, tmp_path):
    from task_coordinator import draft_status

    for change, state in (({}, "draft"), ({"draft": False}, "ready"), ({"state": "closed"}, "closed"),
                          ({"state": "closed", "merged": True}, "merged")):
        monkeypatch.setattr(draft_status, "gh", lambda args, root, change=change: json.dumps(pull(**change)))
        seen = draft_status.read_pull(tmp_path, REPO, 7, URL, APPROVAL)
        assert seen["state"] == state and seen["same_commit"]


def runs_page(runs, total=None):
    return json.dumps([{"total_count": len(runs) if total is None else total, "check_runs": [run]} for run in runs])


@pytest.mark.parametrize(
    ("runs", "match"),
    [
        pytest.param([{"id": 1, "head_sha": "a" * 40, "status": "queued"},
                      {"id": 1, "head_sha": "a" * 40, "status": "queued"}], "Inconsistent", id="duplicate-ids"),
        pytest.param([{"id": 1, "head_sha": "c" * 40, "status": "queued"}], "Inconsistent", id="other-head"),
    ],
)
def test_check_runs_reject_inconsistent_pages(monkeypatch, tmp_path, runs, match):
    from task_coordinator import draft_status

    monkeypatch.setattr(draft_status, "gh", lambda args, root: runs_page(runs))
    with pytest.raises(WorkError, match=match):
        draft_status.check_runs(tmp_path, REPO, "a" * 40)


@pytest.mark.parametrize("payload", ["[]", None])
def test_check_runs_reject_empty_or_missing_pages(monkeypatch, tmp_path, payload):
    from task_coordinator import draft_status

    monkeypatch.setattr(draft_status, "gh", lambda args, root: payload or runs_page([{"id": 1, "head_sha": "a" * 40,
                                                                                      "status": "queued"}], total=3))
    with pytest.raises(WorkError, match="Incomplete"):
        draft_status.check_runs(tmp_path, REPO, "a" * 40)


def test_old_github_cli_reports_missing_slurp(monkeypatch, tmp_path):
    from task_coordinator import draft_status

    def old_gh(args, root):
        if args[-1] == "--help":
            return b"Usage: gh api <endpoint>\n  --paginate   Make additional HTTP requests\n"
        raise work_adapter.CommandError("gh command failed (exit 1)")

    monkeypatch.setattr(draft_status, "gh", old_gh)
    with pytest.raises(WorkError, match=r"GitHub CLI 2\.48 or newer"):
        draft_status.check_runs(tmp_path, REPO, "a" * 40)


def test_check_runs_failure_with_supported_cli_is_not_misreported(monkeypatch, tmp_path):
    from task_coordinator import draft_status

    def failing(args, root):
        if args[-1] == "--help":
            return b"      --paginate\n      --slurp   Use with --paginate\n"
        raise work_adapter.CommandError("gh command failed (exit 1)")

    monkeypatch.setattr(draft_status, "gh", failing)
    with pytest.raises(work_adapter.CommandError, match="exit 1"):
        draft_status.check_runs(tmp_path, REPO, "a" * 40)
