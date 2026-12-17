"""Operator-run validation and one-shot draft approval for retained patches."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from task_coordinator.draft_status import read_pull, require_absent
from task_coordinator.markdown_check import check_markdown
from task_coordinator.specification import binding as profile_binding
from task_coordinator.specification import require_profile, workflow_event
from task_coordinator.work_adapter import (
    BASE_MOVED,
    BASH_WARNING,
    GIT,
    MAX_FILES,
    MAX_PATCH_BYTES,
    CommandError,
    Outcome,
    WorkError,
    command,
    eligible,
    fetch_issue,
    gh,
    git,
    git_identity,
    host_env,
    input_digest,
    publish_draft,
    read_result,
)
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy, policy_data, valid_path
from task_coordinator.workflow import load_workflow


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blocked_attempt(journal: WorkJournal, attempt: int) -> dict:
    row = next((r for r in journal.history() if r["id"] == attempt), None)
    if not row or row["state"] != "blocked" or row["detail"] not in {BASH_WARNING, BASE_MOVED}:
        raise WorkError("Only a publication blocked by Bash denials or a moved base can be reviewed")
    return row


def snapshot(journal: WorkJournal, row: dict, policy: WorkPolicy) -> tuple[Target, Path, dict]:
    """Bind the private intent and retained patch to immutable Git objects, never the agent workspace."""
    root = journal.root / f"attempt-{row['id']}"
    repo = root / "trusted"
    artifact = root / "changes.patch"
    trace = root / "agent.log"
    intent = root / "intent.json"
    if (str(artifact) != row["artifact"] or any(p.is_symlink() for p in (root, repo, artifact, trace, intent))
            or not (repo / ".git").is_dir() or (repo / ".git").is_symlink()
            or not artifact.is_file() or not 0 < artifact.stat().st_size <= MAX_PATCH_BYTES):
        raise WorkError("Invalid retained artifact")
    raw = intent.read_bytes()
    data = json.loads(raw)
    target = next((t for t in policy.targets if t.repository == row["target"]), None)
    if not target or not isinstance(data, dict) or data.get("target") != target.repository:
        raise WorkError("Repository no longer authorized")
    number = data.get("issue")
    base = git(["rev-parse", "HEAD"], repo).decode().strip()
    direct = "commit_sha" in data
    if direct:
        # Normal publication committed locally before its last live base check.
        if (row["detail"] != BASE_MOVED or data["commit_sha"] != base
                or git(["rev-parse", "HEAD^{tree}"], repo) != git(["write-tree"], repo)):
            raise WorkError("Unexpected retained commit")
        base = git(["rev-parse", "HEAD^"], repo).decode().strip()
    bash_denied = read_result(trace)
    local = row["state"] == "prepared"
    if not local and direct == bash_denied:
        raise WorkError("Agent result does not match original publication path")
    previous_phase = "draft_checked" if local and workflow_event(row) else "validated"
    if not direct and row["detail"] == BASE_MOVED and not any(
            event["phase"] == previous_phase for event in row.get("reviews", [])):
        raise WorkError("Missing previous validation")
    expected_publish = not local
    branch = git(["symbolic-ref", "--short", "HEAD"], repo).decode().strip()
    if (type(number) is not int or number < 1 or row["issue"] != f"{target.repository}#{number}"
            or data.get("publish") is not expected_publish
            or data.get("branch") != f"task-coordinator/issue-{number}"
            or data.get("base_sha") != base or data.get("base") != branch
            or not re.fullmatch("[0-9a-f]{64}", str(data.get("input_digest", "")))):
        raise WorkError("Original publication intent, base or denial evidence is invalid")

    tree = git(["write-tree"], repo).decode().strip()
    patch = checked_diff(repo, target, base, tree)
    if patch != artifact.read_bytes():
        raise WorkError("Retained patch differs from trusted Git tree")
    # Preserve existing validation IDs when the optional transition rule is absent.
    policy_dict = policy_data(policy)
    for entry in policy_dict["targets"]:
        if entry["verified_label"] is None:
            del entry["verified_label"]
    return target, repo, {
        "issue": number, "base": branch, "base_sha": base, "tree": tree, "input_digest": data["input_digest"],
        "patch_sha256": digest(patch), "intent_sha256": digest(raw), "trace_sha256": digest(trace.read_bytes()),
        "policy_sha256": digest(json.dumps(policy_dict, sort_keys=True).encode()),
    }


def checked_diff(repo: Path, target: Target, base: str, tree: str) -> bytes:
    changes = git(["diff", "--raw", "--no-renames", "-z", base, tree, "--"], repo).split(b"\0")[:-1]
    if not changes or len(changes) > 2 * MAX_FILES:
        raise WorkError("Empty or oversized change set")
    for meta, path in zip(changes[::2], changes[1::2], strict=True):
        if (not target.permits(path.decode()) or
                any(mode not in {b"100644", b"100755", b"000000"} for mode in meta[1:].split()[:2])):
            raise WorkError("Patch outside current scope or unsafe file type")
    patch = git(["diff", "--binary", "--no-ext-diff", "--no-renames", base, tree, "--"], repo)
    if not patch or len(patch) > MAX_PATCH_BYTES:
        raise WorkError("Invalid patch size")
    return patch


def live_tip(repo: Path, target: Target, binding: dict, label: str) -> str:
    current = fetch_issue(target, binding["issue"], repo)
    if not eligible(current, label) or input_digest(current) != binding["input_digest"]:
        raise WorkError("Issue changed or readiness revoked")
    branch = gh(["api", f"repos/{target.repository}", "--jq", ".default_branch"], repo).decode().strip()
    if branch != binding["base"]:
        raise WorkError("Default branch name changed")
    ref = f"refs/heads/{branch}"
    remote = git(["ls-remote", "--exit-code", f"https://github.com/{target.repository}.git", ref], repo).split()
    if len(remote) != 2 or remote[1].decode() != ref or not re.fullmatch(rb"[a-f0-9]{40}", remote[0]):
        raise WorkError("Unable to pin current branch")
    return remote[0].decode()


def fetch_tip(repo: Path, target: Target, tip: str) -> None:
    git(["fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
         f"https://github.com/{target.repository}.git", tip], repo)


def reapply(repo: Path, target: Target, original: dict, tip: str, directory: Path, *, create: bool) -> dict:
    """Rebuild from the original patch in an isolated Git index, without moving HEAD."""
    if not re.fullmatch("[0-9a-f]{40}", tip) or tip == original["base_sha"]:
        raise WorkError("Expected a new default branch revision")
    git(["merge-base", "--is-ancestor", original["base_sha"], tip], repo)
    patch = (repo.parent / "changes.patch").read_bytes()
    if digest(patch) != original["patch_sha256"]:
        raise WorkError("Source patch changed")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(host_env(), GIT_INDEX_FILE=str(Path(tmp) / "index"), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull)
        command(GIT + ["read-tree", tip], cwd=repo, env=env)
        command(GIT + ["apply", "--cached", "--whitespace=nowarn", "-"], cwd=repo, env=env, input_data=patch)
        tree = command(GIT + ["write-tree"], cwd=repo, env=env).decode().strip()
    candidate = checked_diff(repo, target, tip, tree)
    output = directory / "changes.patch"
    if create:
        with output.open("xb") as stream:
            stream.write(candidate)
    elif directory.is_symlink() or output.is_symlink() or output.read_bytes() != candidate:
        raise WorkError("Refreshed patch changed")
    return dict(original, base_sha=tip, tree=tree, patch_sha256=digest(candidate))


def check_source(row: dict, original: dict, tests: list[str]) -> None:
    """Retain the original evidence and never silently reduce the operator's suite."""
    previous = [e["evidence"] for e in row.get("reviews", []) if e["phase"] in {"validated", "draft_checked", "workflow_checked"}]
    if previous:
        evidence = previous[-1]
        if original != evidence.get("original", evidence["binding"]):
            raise WorkError("Original evidence changed")
        if not set(evidence["tests"]).issubset(tests):
            raise WorkError("Keep all previous test files")


def run_suite(repo: Path, revision: str, python: Path, tests: list[str], timeout: int, log: Path) -> Counter:
    """Export an exact tree with a disposable index. Only run trusted repositories and reviewed patches."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "source"
        source.mkdir()
        env = dict(host_env(github=True), GIT_INDEX_FILE=str(root / "index"))
        for args in (["read-tree", revision], ["checkout-index", "--all", f"--prefix={source}/"]):
            command(GIT + args, cwd=repo, env=env, timeout=timeout)
        for test in tests:
            path = source / test
            if not path.is_file() or not path.resolve().is_relative_to(source.resolve()):
                raise WorkError("Selected test file missing from snapshot")
        report = root / "results.xml"
        test_env = {"HOME": tmp, "TMPDIR": tmp, "PATH": f"{python.parent}{os.pathsep}{os.environ['PATH']}",
                    "PYTHONPATH": str(source / "src"), "PYTHONNOUSERSITE": "1"}
        with log.open("xb") as output:
            command([str(python), "-B", "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q",
                     "--junitxml", str(report), "--", *tests], cwd=source, env=test_env, timeout=timeout, output=output)
        return passing_cases(report)


def passing_cases(report: Path) -> Counter:
    """Reject a green exit with absent, skipped or invalid test evidence."""
    try:
        cases = ElementTree.parse(report).findall(".//testcase")
    except (ElementTree.ParseError, OSError) as exc:
        raise WorkError("Missing or malformed pytest report") from exc
    if not cases or any(not c.get("name") or any(c.find(tag) is not None
                        for tag in ("failure", "error", "skipped")) for c in cases):
        raise WorkError("Empty, skipped or unsuccessful test results")
    return Counter((c.get("classname"), c.get("name")) for c in cases)


def validate(journal: WorkJournal, attempt: int, policy: WorkPolicy, python: Path, tests: list[str],
             *, refresh: bool = False, local: bool = False, workflow: Path | None = None) -> dict:
    with journal.session():
        if workflow and refresh:
            local = True
        if local:
            rows = journal.history()
            row = next((r for r in rows if r["id"] == attempt), None)
            if (not row or row["state"] != "prepared" or (refresh and not workflow)
                    or any(r["issue"] == row["issue"] and r["id"] > attempt for r in rows)):
                raise WorkError("Only prepared local patches can be checked")
        else:
            row = blocked_attempt(journal, attempt)
        if not workflow and refresh != (row["detail"] == BASE_MOVED):
            raise WorkError("Use work-refresh only for a moved base and work-validate for Bash denials")
        spec = workflow_event(row)
        if (spec is None) != (workflow is None):
            raise WorkError("Workflow attempts require --workflow and legacy attempts exclude it")
        if spec:
            profile = require_profile(load_workflow(workflow, policy), row["target"])
            if not local or profile_binding(profile, policy)["config_sha256"] != spec["config_sha256"]:
                raise WorkError("Workflow or policy changed")
        validation = uuid.uuid4().hex
        evidence = {"validation": validation, "python": str(python.absolute()), "tests": tests, "counts": []}
        journal.review(attempt, "validating", evidence)
        step = "scope"
        try:
            if not tests or any(not valid_path(t) or not t.endswith(".py") or t.startswith("-") for t in tests):
                raise WorkError("Select relative Python test files")
            target, repo, original = snapshot(journal, row, policy)
            if spec:
                step = "workflow inputs"
                if (original["input_digest"] != spec["input_digest"]
                        or (not refresh and live_tip(repo, target, original, policy.ready_label) != original["base_sha"])):
                    raise WorkError("Workflow inputs changed")
                evidence["workflow"] = spec
                if target.workflow_drafts and "publish-draft" in profile.actions:
                    evidence["draft_requested"] = True
            binding = original
            logs = repo.parent / f"validation-{validation}"
            logs.mkdir(mode=0o700)
            if refresh:
                check_source(row, original, tests)
                evidence["original"] = original
                step = "live inputs"
                tip = live_tip(repo, target, original, policy.ready_label)
                evidence["new_base"] = tip
                step = "fetch"
                fetch_tip(repo, target, tip)
                step = "reapply"
                binding = reapply(repo, target, original, tip, logs, create=True)
                evidence["artifact"] = str(logs / "changes.patch")
            evidence["binding"] = binding
            step = "Markdown"
            markdown = check_markdown(repo, binding["base_sha"], binding["tree"], git)
            if markdown:
                evidence["markdown"] = markdown
                if markdown["broken"]:
                    raise WorkError("Broken Markdown links")
            results = []
            for step, key in (("baseline", "base_sha"), ("candidate", "tree")):
                cases = run_suite(repo, binding[key], python.absolute(), tests, policy.timeout_seconds,
                                  logs / f"{step}.log")
                results.append(cases)
                evidence["counts"].append(cases.total())
            if results[0] - results[1]:
                raise WorkError("Candidate omitted baseline test cases")
            step = "integrity"
            if snapshot(journal, row, policy)[2] != original:
                raise WorkError("Evidence changed during validation")
            if spec and not refresh:
                step = "workflow recheck"
                if live_tip(repo, target, original, policy.ready_label) != original["base_sha"]:
                    raise WorkError("Workflow base changed")
            if refresh:
                if reapply(repo, target, original, tip, logs, create=False) != binding:
                    raise WorkError("Candidate changed during validation")
                step = "live recheck"
                if live_tip(repo, target, original, policy.ready_label) != tip:
                    raise WorkError("Default branch moved again")
        except (WorkError, OSError, ValueError, ImportError, RecursionError, subprocess.SubprocessError) as exc:
            journal.review(attempt, "validation_failed", dict(evidence, step=step))
            raise WorkError(f"Validation failed at {step}. Inspect private work-status and validation logs") from exc
        phase = "workflow_checked" if spec else "checked" if local else "validated"
        journal.review(attempt, "draft_checked" if evidence.get("draft_requested") else phase, evidence)
        return evidence


def approve(journal: WorkJournal, attempt: int, policy: WorkPolicy, validation: str,
            workflow: Path | None = None) -> Outcome:
    with journal.session():
        if workflow:
            rows = journal.history()
            row = next((r for r in rows if r["id"] == attempt), None)
            if (not row or row["state"] != "prepared" or not workflow_event(row)
                    or any(r["issue"] == row["issue"] and r["id"] > attempt for r in rows)
                    or any(r["target"] == row["target"] and r["state"] in {"unknown", "running"} for r in rows)):
                raise WorkError("Expected available latest prepared workflow attempt")
        else:
            row = blocked_attempt(journal, attempt)
        latest = row.get("reviews", [None])[-1]
        expected = "draft_checked" if workflow else "validated"
        if not latest or latest["phase"] != expected or latest["evidence"]["validation"] != validation:
            raise WorkError("Explicit approval requires the latest successful validation ID")
        try:
            target, repo, binding = snapshot(journal, row, policy)
            evidence = latest["evidence"]
            if workflow:
                profile = require_profile(load_workflow(workflow, policy), target.repository)
                spec = workflow_event(row)
                if (not target.workflow_drafts or "publish-draft" not in profile.actions
                        or spec != evidence.get("workflow") or spec["input_digest"] != binding["input_digest"]
                        or profile_binding(profile, policy)["config_sha256"] != spec["config_sha256"]
                        or not evidence.get("draft_requested") or len(evidence["counts"]) != 2
                        or any(type(n) is not int or n <= 0 for n in evidence["counts"])):
                    raise WorkError("Workflow draft permission or evidence changed")
            if "original" in evidence or (not workflow and row["detail"] == BASE_MOVED):
                if binding != evidence.get("original"):
                    raise WorkError("Original evidence changed or fresh validation required")
                binding = reapply(repo, target, binding, evidence["new_base"],
                                  repo.parent / f"validation-{validation}", create=False)
            if binding != evidence["binding"]:
                raise WorkError("Patch, intent, trace or policy changed since validation")
            markdown = check_markdown(repo, binding["base_sha"], binding["tree"], git)
            if markdown != evidence.get("markdown") or (markdown and markdown["broken"]):
                raise WorkError("Markdown evidence changed or missing. Validate again")
        except (WorkError, OSError, ValueError, ImportError, RecursionError, subprocess.SubprocessError):
            journal.review(attempt, "invalidated", {"validation": validation})
            raise
        number = binding["issue"]
        base = binding["base"]
        if workflow:
            try:
                if live_tip(repo, target, binding, policy.ready_label) != binding["base_sha"]:
                    raise WorkError("Base moved. Run work-refresh with --workflow")
                require_absent(repo, target.repository, number)
            except (CommandError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
                # A failed read is not drift and nothing was written: keep the check approvable.
                raise WorkError("Unable to read GitHub state. Nothing was published and the check is still valid. "
                                "Retry the approval") from exc
            except (WorkError, ValueError):
                journal.review(attempt, "invalidated", {"validation": validation, "step": "live inputs"})
                raise
        else:
            current = gh(["api", f"repos/{target.repository}", "--jq", ".default_branch"], repo).decode().strip()
            if current != base:
                journal.review(attempt, "invalidated", {"validation": validation})
                raise WorkError("Default branch changed")
        identity = git_identity(repo)
        # Commit the verified tree by ID. Neither a mutable index nor the working copy is the publication source.
        commit = git([*identity, "commit-tree", binding["tree"], "-p", binding["base_sha"],
                      "-m", f"Implement issue #{number}"], repo).decode().strip()
        approval = {"validation": validation, "commit": commit}
        if workflow:
            approval.update(base=base, workflow_draft=True)
            journal.change(attempt, "prepared", "running", "approved", approval, "Workflow publication requested")
        else:
            journal.review(attempt, "approved", approval)
        try:
            result = publish_draft(repo, target, number, base, binding["base_sha"], binding["input_digest"],
                                   policy.ready_label, commit=commit, counts=tuple(evidence["counts"]))
            if workflow and result.state == "draft_pr":
                observed = read_pull(repo, target.repository, number, result.artifact, approval)
                if not observed["same_commit"] or observed["state"] != "draft":
                    raise WorkError("Draft not confirmed")
        except (WorkError, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            result = Outcome("unknown", "Publication interrupted. Reconcile branch and PR before further work")
        if workflow and result.state == "blocked":
            result = Outcome("prepared", result.detail, row["artifact"])
        journal.finish(attempt, result.state, result.detail, result.artifact or row["artifact"])
        return result
