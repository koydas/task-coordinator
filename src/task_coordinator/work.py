"""Local foreground work session: deterministic dispatch, bounded batches, fail-closed effects."""
import argparse
import json
import re
import signal
import sqlite3
import subprocess
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial
from pathlib import Path

from task_coordinator.agent_backend import AgentBackend
from task_coordinator.core import Rule, matching_actions
from task_coordinator.github import fetch_open_issues
from task_coordinator.local_dashboard import save_preview, serve_dashboard
from task_coordinator.specification import check_spec, require_profile
from task_coordinator.work_adapter import Outcome, WorkError, execute_ticket, fetch_issue, preflight
from task_coordinator.work_dashboard import write_work_dashboard
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy, load_policy
from task_coordinator.work_recovery import claim, observe, rearm, reconcile, transition
from task_coordinator.work_review import approve, validate
from task_coordinator.workflow import forecast, load_workflow

DEFAULT_STATE = Path.home() / ".local/state/task-coordinator/work"
DEFAULT_CONFIG = Path("config/work.local.json")


def discover(policy: WorkPolicy, token: str) -> list[tuple[Target, str]]:
    """Complete every allowed repository scan before scheduling; no wildcard authority."""
    rule = Rule("implement-ready", "open", frozenset({policy.ready_label}), "implement")
    eligible = []
    for target in policy.targets:
        items = fetch_open_issues(*target.repository.split("/"), token=token)
        eligible.extend((target, item.external_id) for item in items if matching_actions(item, [rule]))
    return sorted(eligible, key=lambda entry: (entry[0].repository, int(entry[1].split("#")[1])))


def plan(eligible: list[tuple[Target, str]], journal: WorkJournal) -> list[tuple[Target, str]]:
    """Do not reschedule a previously attempted issue or a target with uncertain effects."""
    history = journal.history()
    seen = {row["issue"] for row in history}
    blocked = {row["target"] for row in history if row["state"] in {"running", "unknown"}}
    return [(target, issue) for target, issue in eligible if issue not in seen and target.repository not in blocked]


def run_attempt(target: Target, issue: str, attempt: int, policy: WorkPolicy, journal: WorkJournal,
                publish: bool, adapter: Callable = execute_ticket) -> Outcome:
    root = journal.root / f"attempt-{attempt}"
    try:
        root.mkdir(mode=0o700)
        result = adapter(target, int(issue.split("#")[1]), policy.ready_label, root, policy.timeout_seconds, publish)
    except (WorkError, OSError, ValueError, subprocess.SubprocessError) as exc:
        # Output from external commands may contain private data; only record trusted classifications.
        detail = str(exc) if isinstance(exc, WorkError) else type(exc).__name__
        result = Outcome("failed", detail)
    if result.markdown:
        journal.review(attempt, "markdown", result.markdown)
    journal.finish(attempt, result.state, result.detail, result.artifact)
    return result


def run_round(eligible: list[tuple[Target, str]], policy: WorkPolicy, journal: WorkJournal, remaining: int,
              publish: bool, adapter: Callable = execute_ticket, emit: Callable = print) -> int:
    """Atomically reserve at most one item per repo; run independent attempts concurrently."""
    assigned = []
    for target, issue in plan(eligible, journal):
        if len(assigned) >= min(policy.max_active, remaining):
            break
        attempt = journal.reserve(issue, target.repository)
        if attempt is not None:
            assigned.append((target, issue, attempt))
            emit(f"START {issue} (attempt {attempt})")
    with ThreadPoolExecutor(max_workers=policy.max_active) as pool:
        futures = [(issue, pool.submit(run_attempt, target, issue, attempt, policy, journal, publish, adapter))
                   for target, issue, attempt in assigned]
        for issue, future in futures:
            result = future.result()
            emit(f"{result.state.upper()} {issue}: {result.detail}" +
                 (f" | {result.artifact}" if result.artifact else ""))
    return len(assigned)


def add_work_arguments(commands) -> None:
    cmd = commands.add_parser("work", help="Plan or run a bounded local work session")
    cmd.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    cmd.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
    cmd.add_argument("--workflow", type=Path, help="Forecast a private workflow profile (preview only)")
    cmd.add_argument("--save-preview", action="store_true", help="Save private dashboard input during preview")
    cmd.add_argument("--execute", action="store_true", help="Explicitly enable Claude Code dispatch")
    cmd.add_argument("--publish", action="store_true", help="Also publish draft PRs; requires --execute")
    cmd.add_argument("--engine", choices=("claude", "ollama"), default="claude",
                     help="Claude subscription (default) or explicitly selected local Ollama model")
    cmd.add_argument("--model", help="Model alias for Claude or an installed local tag for Ollama")
    cmd.add_argument("--once", action="store_true", help="Exit after one bounded batch")
    for name, help_text in (
        ("work-observe", "Read a workflow PR and its GitHub check runs"),
        ("work-prepare", "Prepare one local workflow candidate"),
        ("work-reconcile", "Confirm an observed outcome without retrying"),
        ("work-rearm", "Queue a local retry of a specific attempt"),
        ("work-retry", "Run one queued local attempt"),
        ("work-cancel", "Cancel an unclaimed local retry"),
        ("work-check", "Independently check a prepared local patch"),
        ("work-transition", "Approve one configured GitHub label after a local check"),
        ("work-status", "Inspect real local attempts and review evidence"),
        ("work-dashboard", "Write a private read-only HTML snapshot in the state directory"),
        ("work-validate", "Check base and blocked patch with selected pytest files"),
        ("work-refresh", "Reapply a blocked patch to the new default branch tip and rerun tests"),
        ("work-approve", "Approve one validated patch for draft publication"),
    ):
        sub = commands.add_parser(name, help=help_text, allow_abbrev=False)
        sub.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
        if name == "work-dashboard":
            sub.add_argument("--serve", action="store_true", help="Serve a private loopback dashboard")
            sub.add_argument("--simulation-db", type=Path, help="Optional simulation journal for --serve")
            sub.add_argument("--show-patches", action="store_true", help="Include verified patch text with --serve")
            sub.add_argument("--allow-cancel", action="store_true", help="Allow queued retry cancellation with --serve")
        if name not in {"work-status", "work-dashboard", "work-cancel"}:
            sub.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
            if name != "work-prepare":
                sub.add_argument("--attempt", type=int, required=True)
        if name in {"work-prepare", "work-check", "work-rearm", "work-retry", "work-approve", "work-refresh"}:
            sub.add_argument("--workflow", type=Path, required=name == "work-prepare")
        if name == "work-prepare":
            sub.add_argument("--issue", required=True)
        if name == "work-cancel":
            sub.add_argument("--attempt", type=int, required=True)
        if name == "work-reconcile":
            sub.add_argument("--expect", choices=["absent", "draft", "label"], required=True)
        if name == "work-transition":
            sub.add_argument("--approve-label", required=True)
            sub.add_argument("--validation", required=True)
        if name in {"work-retry", "work-prepare"}:
            sub.add_argument("--execute", action="store_true", required=True)
            sub.add_argument("--engine", choices=("claude", "ollama"), default="claude")
            sub.add_argument("--model")
        if name in {"work-validate", "work-refresh", "work-check"}:
            sub.add_argument("--python", type=Path, required=True, help="Trusted environment with pytest")
            sub.add_argument("--test", action="append", required=True, help="Relative test file, repeatable")
        if name == "work-approve":
            sub.add_argument("--validation", required=True, help="Exact successful validation ID")
            sub.add_argument("--publish", action="store_true", required=True, help="Authorize one draft PR")


def workflow_worker(*args, **kwargs):
    result = execute_ticket(*args, **kwargs)
    # Local eligibility can change after reservation. Preserve an explicit rearm path.
    return replace(result, state="failed") if result.state == "blocked" else result


def prepare_command(args, root):
    policy = load_policy(args.config)
    profiles = load_workflow(args.workflow, policy)
    repo, _, number = args.issue.lower().partition("#")
    profile = require_profile(profiles, repo)
    if not re.fullmatch(r"[1-9][0-9]*", number):
        raise WorkError("Expected owner/repository#number")
    target = next(t for t in policy.targets if t.repository == repo)
    backend = AgentBackend(args.engine, args.model)
    journal = WorkJournal(root)
    with journal.session():
        issue = args.issue.lower()
        if not plan([(target, issue)], journal):
            raise WorkError("Already attempted or target unavailable")
        spec = check_spec(fetch_issue(target, int(number), root), profile, policy)
        preflight(root, True, False, backend)
        attempt = journal.reserve(issue, repo, workflow=spec)
        if attempt is None:
            raise WorkError("Attempt unavailable")
        adapter = partial(workflow_worker, backend=backend, expected_digest=spec["input_digest"])
        result = run_attempt(target, issue, attempt, policy, journal, False, adapter)
        print(f"Attempt {attempt} · {result.state}: {result.detail}")
        if result.state != "prepared":
            raise WorkError("No prepared candidate. Inspect work-status")


def work_command(args: argparse.Namespace) -> None:
    if args.workflow and (args.execute or args.publish):
        raise ValueError("--workflow is preview only")
    if args.save_preview and args.execute:
        raise ValueError("--save-preview requires preview mode")
    if args.publish and not args.execute:
        raise ValueError("--publish requires --execute")
    backend = AgentBackend(args.engine, args.model)
    policy = load_policy(args.config)
    policy = replace(policy, max_active=min(policy.max_active, backend.max_parallel))
    profiles = load_workflow(args.workflow, policy) if args.workflow else None
    journal = WorkJournal(args.state_dir.expanduser().absolute())
    token = preflight(journal.root, args.execute, args.publish, backend)
    if profiles:
        items = [(repo, item) for repo in sorted(profiles)
                 for item in fetch_open_issues(*repo.split("/"), token=token)]
        plans = forecast(policy, profiles, items, journal.history())
        if args.save_preview:
            save_preview(journal.root, policy, [], plans=plans)
        print(json.dumps({"mode": "workflow-preview", "plans": plans}, indent=2))
        return
    if not args.execute:
        eligible = discover(policy, token)
        candidates = plan(eligible, journal)
        if args.save_preview:
            save_preview(journal.root, policy, [issue for _, issue in eligible])
        print(json.dumps({"mode": "preview", "eligible_unattempted": [issue for _, issue in candidates]}, indent=2))
        return
    stop = threading.Event()
    previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        with journal.session():
            print(f"WORK MODE | {backend.engine}:{backend.model or 'default'} | "
                  f"{'draft PRs' if args.publish else 'local patches'} | "
                  f"max {policy.max_active} concurrent / 1 per repository / {policy.max_tickets} tickets")
            total = session_loop(policy, journal, token, args.publish, args.once, stop,
                                 adapter=partial(execute_ticket, backend=backend))
            print(f"Session finished: {total} attempt(s). Inspect with task-coordinator work-status.")
    except KeyboardInterrupt:
        print("Session stopped; inspect the journal before restarting. No automatic retries.")
    finally:
        signal.signal(signal.SIGTERM, previous)


def session_loop(policy: WorkPolicy, journal: WorkJournal, token: str, publish: bool, once: bool,
                 stop: threading.Event, *, adapter: Callable, emit: Callable = print) -> int:
    """Poll until the ticket budget is spent. A stop request drains: the running attempt
    finishes and is recorded, no new one starts, so a supervisor's SIGTERM never strands
    an attempt as unknown."""
    total = 0
    while total < policy.max_tickets and not stop.is_set():
        total += run_round(discover(policy, token), policy, journal, policy.max_tickets - total, publish,
                           adapter=adapter, emit=emit)
        if once or total >= policy.max_tickets or stop.is_set():
            break
        stop.wait(policy.poll_seconds)
    if stop.is_set():
        emit("Stop requested: the current attempt finished; no new ticket started.")
    return total


def handle_work(args: argparse.Namespace, parser: argparse.ArgumentParser) -> bool:
    if not args.command or (args.command != "work" and not args.command.startswith("work-")):
        return False
    try:
        if args.command == "work":
            work_command(args)
            return True
        root = args.state_dir.expanduser().absolute()
        if args.command == "work-prepare":
            prepare_command(args, root)
            return True
        if not (root / "work.sqlite").is_file():
            raise ValueError("No real work journal at the requested state directory")
        if args.command == "work-dashboard":
            if args.serve:
                serve_dashboard(root, args.simulation_db, allow_cancel=args.allow_cancel,
                                show_patches=args.show_patches)
                return True
            if args.simulation_db or args.allow_cancel or args.show_patches:
                raise ValueError("--simulation-db, --show-patches and --allow-cancel require --serve")
        journal = WorkJournal(root)
        if args.command == "work-status":
            print(json.dumps({"mode": "work", "attempts": journal.history()}, indent=2))
        elif args.command == "work-dashboard":
            print(write_work_dashboard(root, journal.history()))
        elif args.command in {"work-validate", "work-refresh", "work-check"}:
            evidence = validate(journal, args.attempt, load_policy(args.config), args.python.expanduser(), args.test,
                                refresh=args.command == "work-refresh", local=args.command == "work-check",
                                workflow=getattr(args, "workflow", None))
            local = args.command == "work-check" or bool(evidence.get("workflow"))
            status = "checked locally" if local and not evidence.get("draft_requested") else "awaiting human approval"
            print(json.dumps({"status": status, **evidence}, indent=2))
        elif args.command == "work-cancel":
            journal.cancel(args.attempt)
            print("Cancelled queued retry")
        elif args.command == "work-approve":
            result = approve(journal, args.attempt, load_policy(args.config), args.validation, args.workflow)
            if result.state != "draft_pr":
                raise WorkError(f"{result.state}: {result.detail}")
            print(result.artifact)
        else:
            policy = load_policy(args.config)
            with journal.session():
                if args.command == "work-observe":
                    print(json.dumps(observe(journal, policy, args.attempt), indent=2))
                elif args.command == "work-reconcile":
                    print(reconcile(journal, policy, args.attempt, args.expect))
                elif args.command == "work-rearm":
                    print(f"Queued local attempt {rearm(journal, policy, args.attempt, args.workflow)}")
                elif args.command == "work-transition":
                    transition(journal, policy, args.attempt, args.validation, args.approve_label)
                    print("Verified label confirmed")
                elif args.command == "work-retry":
                    backend = AgentBackend(args.engine, args.model)
                    preflight(root, True, False, backend)
                    target, issue, expected = claim(journal, policy, args.attempt, args.workflow)
                    worker = workflow_worker if args.workflow else execute_ticket
                    adapter = partial(worker, backend=backend, expected_digest=expected)
                    print(f"START {issue} (attempt {args.attempt})", flush=True)
                    result = run_attempt(target, issue, args.attempt, policy, journal, False, adapter)
                    print(f"{result.state.upper()} {issue}: {result.detail}")
    except (KeyError, TypeError, AttributeError, IndexError):
        parser.error("Invalid provider response or incomplete journal evidence")
    except (WorkError, ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc) if not isinstance(exc, subprocess.SubprocessError) else type(exc).__name__)
    return True
