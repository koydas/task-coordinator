"""Read GitHub draft identity and check runs for one pinned head."""

import json
import re
from collections import Counter
from pathlib import Path

from task_coordinator.work_adapter import CommandError, WorkError, gh, git


def require_absent(root: Path, repository: str, number: int) -> None:
    branch = f"task-coordinator/issue-{number}"
    remote = git(["ls-remote", "--refs", f"https://github.com/{repository}.git", f"refs/heads/{branch}"], root)
    query = f"repos/{repository}/pulls?state=all&head={repository.split('/')[0]}:{branch}&per_page=1"
    if remote.strip() or json.loads(gh(["api", query], root)) != []:
        raise WorkError("Existing branch or PR. Inspect GitHub before publication")


def read_pull(root: Path, repository: str, number: int, url: str, approval: dict) -> dict:
    match = re.fullmatch(rf"https://github\.com/{re.escape(repository)}/pull/([1-9][0-9]*)", url, re.IGNORECASE)
    if not match:
        raise WorkError("Invalid draft URL")
    identifier = int(match[1])
    pr = json.loads(gh(["api", f"repos/{repository}/pulls/{identifier}"], root))
    head, base = pr["head"], pr["base"]
    if (
        pr["number"] != identifier
        or head["repo"]["full_name"].lower() != repository
        or base["repo"]["full_name"].lower() != repository
        or head["ref"] != f"task-coordinator/issue-{number}"
        or base["ref"] != approval["base"]
        or not re.fullmatch("[a-f0-9]{40}", head["sha"])
        or type(pr["draft"]) is not bool
        or pr["state"] not in {"open", "closed"}
        or type(pr["merged"]) is not bool
    ):
        raise WorkError("Unexpected pull request identity or state")
    state = "merged" if pr["merged"] else "closed" if pr["state"] == "closed" else "draft" if pr["draft"] else "ready"
    return {"url": url, "head": head["sha"], "state": state, "same_commit": head["sha"] == approval["commit"]}


def check_runs(root: Path, repository: str, sha: str) -> dict:
    path = f"repos/{repository}/commits/{sha}/check-runs?per_page=100"
    try:
        pages = json.loads(gh(["api", "--paginate", "--slurp", path], root))
    except CommandError:
        # Probe the feature, never parse a version: older gh rejects the flag with a generic exit code.
        if b"--slurp" not in gh(["api", "--help"], root):
            raise WorkError("GitHub CLI 2.48 or newer is required for work-observe (gh api --slurp)") from None
        raise
    counts = Counter()
    seen = set()
    for page in pages:
        for run in page["check_runs"]:
            if run["head_sha"] != sha or run["id"] in seen:
                raise WorkError("Inconsistent GitHub check runs")
            seen.add(run["id"])
            outcome = run["conclusion"] if run["status"] == "completed" else "pending"
            counts[outcome or "unknown"] += 1
    if not pages or any(page["total_count"] != len(seen) for page in pages):
        raise WorkError("Incomplete GitHub check runs")
    return dict(counts)
