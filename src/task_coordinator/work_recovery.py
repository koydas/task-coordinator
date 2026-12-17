"""Explicit operator actions for real attempts. Call under the work session lock."""
import json
import re
import subprocess
from pathlib import Path

from task_coordinator.draft_status import check_runs, read_pull
from task_coordinator.specification import check_spec, require_profile, workflow_event
from task_coordinator.work_adapter import WorkError, command, eligible, fetch_issue, gh, git, host_env, input_digest
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy, policy_data
from task_coordinator.work_review import digest, live_tip, snapshot
from task_coordinator.workflow import load_workflow


def selected(journal: WorkJournal, policy: WorkPolicy, attempt: int) -> tuple[dict, Target, int]:
    rows = journal.history()
    row = next((r for r in rows if r["id"] == attempt), None)
    if not row or any(r["issue"] == row["issue"] and r["id"] > attempt for r in rows):
        raise WorkError("Missing or superseded attempt")
    target = next((t for t in policy.targets if t.repository == row["target"]), None)
    if not target or not re.fullmatch(re.escape(target.repository) + r"#[1-9][0-9]*", row["issue"]):
        raise WorkError("Target not authorized")
    return row, target, int(row["issue"].split("#")[1])


def retry_binding(target: Target, number: int, policy: WorkPolicy, root: Path) -> dict:
    issue = fetch_issue(target, number, root)
    if not eligible(issue, policy.ready_label):
        raise WorkError("Issue no longer eligible")
    return {"input_digest": input_digest(issue), "policy": digest(json.dumps(policy_data(policy), sort_keys=True).encode())}


def retry_inputs(row, target, number, policy, root, workflow):
    previous = workflow_event(row)
    if (previous is None) != (workflow is None):
        raise WorkError("Workflow attempts require --workflow and legacy attempts exclude it")
    if previous is None:
        return retry_binding(target, number, policy, root)
    profile = require_profile(load_workflow(workflow, policy), target.repository)
    spec = check_spec(fetch_issue(target, number, root), profile, policy)
    return {"input_digest": spec["input_digest"], "workflow": spec}


def rearm(journal: WorkJournal, policy: WorkPolicy, attempt: int, workflow: Path | None = None) -> int:
    row, target, number = selected(journal, policy, attempt)
    return journal.queue_retry(attempt, retry_inputs(row, target, number, policy, journal.root, workflow))


def claim(journal: WorkJournal, policy: WorkPolicy, attempt: int, workflow: Path | None = None) -> tuple[Target, str, str]:
    row, target, number = selected(journal, policy, attempt)
    if row["state"] != "queued":
        raise WorkError("Expected a queued attempt")
    binding = retry_inputs(row, target, number, policy, journal.root, workflow)
    event = row["reviews"][-1]
    if event["phase"] != "rearmed" or any(event["evidence"].get(k) != v for k, v in binding.items()):
        raise WorkError("Issue or policy changed since rearm")
    journal.change(attempt, "queued", "running", "claimed", binding, "Local retry started")
    return target, row["issue"], binding["input_digest"]


def observe_draft(root: Path, row: dict, target: Target, number: int) -> tuple[str, dict]:
    repo = target.repository
    branch = f"task-coordinator/issue-{number}"
    ref = f"refs/heads/{branch}"
    remote = git(["ls-remote", "--refs", f"https://github.com/{repo}.git", ref], root).split()
    pulls = json.loads(gh(["api", f"repos/{repo}/pulls?state=all&head={repo.split('/')[0]}:{branch}&per_page=2"], root))
    if not remote and pulls == []:
        return "absent", {"branch": branch}
    if not isinstance(pulls, list) or len(pulls) != 1 or len(remote) != 2 or remote[1].decode() != ref:
        raise WorkError("Partial or ambiguous remote effect")
    intent = json.loads((root / f"attempt-{row['id']}" / "intent.json").read_bytes())
    approval = next((e["evidence"] for e in reversed(row.get("reviews", [])) if e["phase"] == "approved"), {})
    commit = approval.get("commit", intent.get("commit_sha"))
    workflow = workflow_event(row) is not None
    expected_publish = not workflow
    if workflow and (not approval.get("workflow_draft") or approval["base"] != intent["base"]):
        raise WorkError("Missing workflow draft approval")
    pr = pulls[0]
    head, base = pr["head"], pr["base"]
    if (intent["target"] != repo or intent["issue"] != number or intent["publish"] is not expected_publish
            or intent["branch"] != branch or not re.fullmatch("[a-f0-9]{40}", commit or "")
            or remote[0].decode() != commit or head["sha"] != commit or head["ref"] != branch
            or head["repo"]["full_name"].lower() != repo or base["repo"]["full_name"].lower() != repo
            or base["ref"] != intent["base"] or pr["state"] != "open" or pr["draft"] is not True
            or type(pr["number"]) is not int or pr["number"] < 1):
        raise WorkError("Remote draft does not match publication intent")
    return "draft", {"commit": commit, "url": f"https://github.com/{repo}/pull/{pr['number']}"}


def label_observed(issue: dict, evidence: dict) -> bool:
    label = evidence["label"]
    remaining = [item for item in issue["labels"] if item["name"] != label]
    return (len(remaining) + 1 == len(issue["labels"])
            and input_digest(dict(issue, labels=remaining)) == evidence["input_digest"])


def reconcile(journal: WorkJournal, policy: WorkPolicy, attempt: int, expected: str) -> str:
    row, target, number = selected(journal, policy, attempt)
    if row["state"] != "unknown":
        raise WorkError("Only unknown outcomes can be reconciled")
    last = row.get("reviews", [{}])[-1]
    if last.get("phase") == "label_requested":
        label = last["evidence"]["label"]
        current = fetch_issue(target, number, journal.root)
        if label != target.verified_label or not label_observed(current, last["evidence"]):
            raise WorkError("Label effect unconfirmed. Do not repeat the request")
        observed, evidence = "label", last["evidence"]
    else:
        observed, evidence = observe_draft(journal.root, row, target, number)
    if observed != expected:
        raise WorkError(f"Observed {observed}, different from expected outcome")
    state = {"draft": "draft_pr", "label": "labelled", "absent": "no_effect"}[observed]
    journal.change(attempt, "unknown", state, "reconciled", dict(evidence, observed=observed),
                   f"Operator confirmed {observed}", evidence.get("url"))
    return state


def transition(journal: WorkJournal, policy: WorkPolicy, attempt: int, validation: str, label: str) -> None:
    row, target, number = selected(journal, policy, attempt)
    last = row.get("reviews", [{}])[-1]
    if (not label or target.verified_label != label or row["state"] != "prepared"
            or last.get("phase") != "checked" or last["evidence"]["validation"] != validation):
        raise WorkError("Expected configured label and latest local check ID")
    _, repo, binding = snapshot(journal, row, policy)
    if last["evidence"]["binding"] != binding:
        raise WorkError("Patch or policy changed. Check again")
    endpoint = f"repos/{target.repository}"
    if json.loads(gh(["api", f"{endpoint}/labels/{label}"], repo))["name"] != label:
        raise WorkError("Label unavailable")
    if live_tip(repo, target, binding, policy.ready_label) != binding["base_sha"]:
        raise WorkError("Base changed")
    issue = fetch_issue(target, number, repo)
    if (input_digest(issue) != binding["input_digest"]
            or label.lower() in {item["name"].lower() for item in issue["labels"]}):
        raise WorkError("Issue changed or label already present")
    event = {"validation": validation, "label": label, "tree": binding["tree"],
             "input_digest": binding["input_digest"]}
    journal.change(attempt, "prepared", "running", "label_requested", event, "Label approved")
    try:
        command(["gh", "api", "--method", "POST", f"{endpoint}/issues/{number}/labels", "--input", "-"],
                cwd=repo, env=host_env(github=True), input_data=json.dumps({"labels": [label]}).encode())
        current = fetch_issue(target, number, repo)
        if not label_observed(current, event):
            raise WorkError("Unconfirmed label")
    except (WorkError, OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        journal.finish(attempt, "unknown", "Label outcome uncertain. Reconcile before further work", row["artifact"])
        raise WorkError("Label outcome uncertain. Do not retry") from exc
    journal.change(attempt, "running", "labelled", "label_confirmed", event, "Verified label observed")


def observe(journal: WorkJournal, policy: WorkPolicy, attempt: int) -> dict:
    """Record a GitHub snapshot under the session lock. Never change business state."""
    row, target, number = selected(journal, policy, attempt)
    approval = next((e["evidence"] for e in reversed(row.get("reviews", [])) if e["phase"] == "approved"), {})
    if row["state"] != "draft_pr" or not approval.get("workflow_draft"):
        raise WorkError("Expected a confirmed workflow draft")
    result = read_pull(journal.root, target.repository, number, row["artifact"], approval)
    result["checks"] = check_runs(journal.root, target.repository, result["head"])
    journal.review(attempt, "pr_observed", result)
    return result
