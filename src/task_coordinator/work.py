"""Local foreground work session: deterministic dispatch, bounded batches, fail-closed effects."""
import argparse
import json
import sqlite3
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial
from pathlib import Path

from task_coordinator.agent_backend import AgentBackend
from task_coordinator.core import Rule, matching_actions
from task_coordinator.github import fetch_open_issues
from task_coordinator.work_adapter import Outcome, WorkError, execute_ticket, preflight
from task_coordinator.work_journal import WorkJournal
from task_coordinator.work_policy import Target, WorkPolicy, load_policy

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
    cmd.add_argument("--execute", action="store_true", help="Explicitly enable Claude Code dispatch")
    cmd.add_argument("--publish", action="store_true", help="Also publish draft PRs; requires --execute")
    cmd.add_argument("--engine", choices=("claude", "ollama"), default="claude",
                     help="Claude subscription (default) or explicitly selected local Ollama model")
    cmd.add_argument("--model", help="Model alias for Claude or an installed local tag for Ollama")
    cmd.add_argument("--once", action="store_true", help="Exit after one bounded batch")
    status = commands.add_parser("work-status", help="Inspect real local attempts (not simulation)")
    status.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)


def work_command(args: argparse.Namespace) -> None:
    if args.publish and not args.execute:
        raise ValueError("--publish requires --execute")
    backend = AgentBackend(args.engine, args.model)
    policy = load_policy(args.config)
    policy = replace(policy, max_active=min(policy.max_active, backend.max_parallel))
    journal = WorkJournal(args.state_dir.expanduser().absolute())
    token = preflight(journal.root, args.execute, args.publish, backend)
    if not args.execute:
        candidates = plan(discover(policy, token), journal)
        print(json.dumps({"mode": "preview", "eligible_unattempted": [issue for _, issue in candidates]}, indent=2))
        return
    try:
        with journal.session():
            print(f"WORK MODE | {backend.engine}:{backend.model or 'default'} | "
                  f"{'draft PRs' if args.publish else 'local patches'} | "
                  f"max {policy.max_active} concurrent / 1 per repository / {policy.max_tickets} tickets")
            total = 0
            while total < policy.max_tickets:
                total += run_round(discover(policy, token), policy, journal, policy.max_tickets - total, args.publish,
                                   adapter=partial(execute_ticket, backend=backend))
                if args.once or total >= policy.max_tickets:
                    break
                time.sleep(policy.poll_seconds)
            print(f"Session finished: {total} attempt(s). Inspect with task-coordinator work-status.")
    except KeyboardInterrupt:
        print("Session stopped; inspect the journal before restarting. No automatic retries.")


def handle_work(args: argparse.Namespace, parser: argparse.ArgumentParser) -> bool:
    if args.command not in {"work", "work-status"}:
        return False
    try:
        if args.command == "work-status":
            if not (args.state_dir / "work.sqlite").is_file():
                raise ValueError("No real work journal at the requested state directory")
            print(json.dumps({"mode": "work", "attempts": WorkJournal(args.state_dir).history()}, indent=2))
        else:
            work_command(args)
    except (WorkError, ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc) if not isinstance(exc, subprocess.SubprocessError) else type(exc).__name__)
    return True
