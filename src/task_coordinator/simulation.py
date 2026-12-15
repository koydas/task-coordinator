"""Run one local scheduling round over a completed preview, with no external side effects."""
import argparse
import json
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from task_coordinator.github_preview import preview_digest, validated_rows
from task_coordinator.journal import SimulationJournal
from task_coordinator.scheduler import schedule
from task_coordinator.scheduling_types import Candidate, Limits


def candidates_from_preview(report: dict) -> list[Candidate]:
    """Use only the normalized GitHub issue reference and matching rule activation."""
    return [
        Candidate("github", row["id"], row["id"].split("#")[0], match["rule"], match["action"], match["reason"])
        for row in validated_rows(report) for match in row["matches"]
    ]


def run_simulation(
    report: dict, journal: SimulationJournal, limits: Limits, *, reserve_only: bool = False,
    clock: Callable[[], int] = lambda: int(time.time()),
) -> dict:
    """Reserve work before completing any simulated attempts; capacity applies to the entire round."""
    digest = preview_digest(report)
    decisions = schedule(candidates_from_preview(report), journal, limits, clock)
    if not reserve_only:
        decisions = [
            replace(d, state="simulated_success" if journal.finish(d.attempt_id, clock()) else "lease_expired")
            if d.attempt_id is not None else d for d in decisions
        ]
    return {"mode": "simulation", "preview_digest": digest, "limits": asdict(limits),
            "reserve_only": reserve_only, "decisions": [asdict(d) for d in decisions]}


def add_simulation_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--report", type=Path, required=True, help="Completed preview JSON")
    parser.add_argument("--db", type=Path, required=True, help="Local simulated execution journal")
    parser.add_argument("--max-active", type=int, default=3)
    parser.add_argument("--max-per-target", type=int, default=1)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--lease-seconds", type=int, default=300)
    parser.add_argument("--reserve-only", action="store_true", help="Leave no-op leases reserved for recovery tests")


def simulate_command(args: argparse.Namespace) -> dict:
    limits = Limits(args.max_active, args.max_per_target, args.max_attempts, args.lease_seconds)
    report = json.loads(args.report.read_text(encoding="utf-8"))
    validated_rows(report)
    return run_simulation(report, SimulationJournal(args.db), limits, reserve_only=args.reserve_only)
