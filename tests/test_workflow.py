import argparse
import json
from dataclasses import replace
from pathlib import Path

import pytest

from task_coordinator import work
from task_coordinator.core import WorkItem
from task_coordinator.local_dashboard import page
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import load_policy
from task_coordinator.workflow import forecast, load_workflow

CONFIG = Path(__file__).resolve().parents[1] / "config"
POLICY = CONFIG / "work.example.yaml"
PROFILE = CONFIG / "workflow.example.yaml"


def args(root, *flags):
    parser = argparse.ArgumentParser()
    work.add_work_arguments(parser.add_subparsers())
    return parser.parse_args(
        ["work", "--config", str(POLICY), "--state-dir", str(root), "--workflow", str(PROFILE), *flags]
    )


def test_workflow_preview(tmp_path, monkeypatch, capsys):
    calls = []

    def scan(owner, repo, token):
        calls.append(repo)
        return [
            WorkItem("github", f"{owner}/{repo}#{i}", "open", frozenset({"ai-ready"} if i != 1 else ()))
            for i in (10, 2, 1)
        ]

    monkeypatch.setattr(work, "preflight", lambda *args: "test")
    monkeypatch.setattr(work, "fetch_open_issues", scan)
    work.work_command(args(tmp_path, "--save-preview"))
    report = json.loads(capsys.readouterr().out)
    assert calls == ["ai-dev-tools", "repo-orchestrator"]
    assert report["mode"] == "workflow-preview"
    for offset in (0, 3):
        missing, ready, waiting = report["plans"][offset : offset + 3]
        assert missing["reason"] == "Missing labels: ai-ready"
        assert ready["issue"].endswith("#2") and ready["next"] == "validate-spec"
        assert waiting["next"] is None and "one per repository" in waiting["reason"]
    html = page(tmp_path, None)
    assert "Workflow forecast" in html and html.count("Next · validate-spec") == 2
    assert "publish-draft → review" in html and "Missing labels: ai-ready" in html
    assert WorkJournal(tmp_path).history() == []
    saved = (tmp_path / "work-preview.json").read_bytes()
    monkeypatch.setattr(work, "fetch_open_issues", lambda *a, **kw: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        work.work_command(args(tmp_path, "--save-preview"))
    assert (tmp_path / "work-preview.json").read_bytes() == saved


@pytest.mark.parametrize("flag", ["--execute", "--publish"])
def test_no_workflow_dispatch(tmp_path, monkeypatch, flag):
    monkeypatch.setattr(work, "preflight", lambda *args: pytest.fail("preflight"))
    with pytest.raises(ValueError, match="preview only"):
        work.work_command(args(tmp_path, flag))
    assert not (tmp_path / "work.sqlite").exists()


@pytest.mark.parametrize(
    "old,new",
    [
        ("version: 1", "version: true"),
        ("version: 1", "version: 1\nversion: 1"),
        ("version: 1", "version: 1\nexecute: true"),
        ("validate-spec", "merge"),
        ("implement", "validate-spec"),
        ("- implement", ""),
        ("required_tags: []", "required_tags: foo"),
        ("koydas/ai-dev-tools", "other/repo"),
        ("koydas/ai-dev-tools", "KOYDAS/repo-orchestrator"),
        ("tools: development-reference", "tools: missing"),
        ("version: 1", "!!python/object:foo {}"),
    ],
)
def test_invalid_profile(tmp_path, old, new):
    path = tmp_path / "bad.yml"
    path.write_text(PROFILE.read_text().replace(old, new))
    with pytest.raises(ValueError):
        load_workflow(path, load_policy(POLICY))


def test_policy_limits_and_history(tmp_path):
    policy = load_policy(POLICY)
    profiles = load_workflow(PROFILE, policy)
    a, b = sorted(profiles)
    items = [(repo, WorkItem("github", repo + "#1", "open", frozenset({"ai-ready"}))) for repo in (a, b)]
    for key, message in [("max_active", "global capacity"), ("max_tickets", "session limit")]:
        assert message in forecast(replace(policy, **{key: 1}), profiles, items, [])[1]["reason"]
    journal = WorkJournal(tmp_path)
    journal.finish(journal.reserve(a + "#2", a), "unknown", "interrupted")
    journal.finish(journal.reserve(b + "#1", b), "prepared", "local")
    plans = forecast(policy, profiles, items, WorkJournal(tmp_path).history())
    assert "reconcile" in plans[0]["reason"] and "Previously attempted" in plans[1]["reason"]
    assert not any(p["next"] for p in plans)
    profiles[b] = replace(profiles[b], tags=frozenset({"extra"}))
    assert forecast(policy, profiles, items, [])[1]["reason"] == "Missing labels: extra"


def test_subset_and_private_rendering(tmp_path, monkeypatch):
    path = tmp_path / "profile.yaml"
    path.write_text("""version: 1
profiles:
  "<private>":
    required_tags: ["<ready>"]
    actions: [validate-spec]
repositories:
  koydas/ai-dev-tools: "<private>"
""")
    command = args(tmp_path, "--save-preview")
    command.workflow = path
    monkeypatch.setattr(work, "preflight", lambda *a: "test")

    def scan(owner, repo, token):
        assert repo == "ai-dev-tools"
        return [WorkItem("github", f"{owner}/{repo}#1", "open", frozenset({"ai-ready"}))]

    monkeypatch.setattr(work, "fetch_open_issues", scan)
    work.work_command(command)
    html = page(tmp_path, None)
    assert "&lt;private&gt;" in html and "&lt;ready&gt;" in html and "<private>" not in html
    assert "Next ·" not in html and "publish-draft" not in html
