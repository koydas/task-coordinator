"""Discovery, simulation and explicitly enabled local work sessions."""
import argparse
import json
import os
import sqlite3
from pathlib import Path

from task_coordinator.configuration import load_config
from task_coordinator.core import Rule
from task_coordinator.github import fetch_open_issues, fetch_owner_issues
from task_coordinator.journal import SimulationJournal
from task_coordinator.preview import preview
from task_coordinator.service import add_service_arguments, handle_service
from task_coordinator.simulation import add_simulation_arguments, simulate_command
from task_coordinator.work import add_work_arguments, handle_work


def main() -> None:
    """Inspect one repository or all public repositories owned by an account."""
    parser = argparse.ArgumentParser(description="Task Coordinator (real work requires explicit activation)")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    commands = parser.add_subparsers(dest="command")
    for name in ("issues", "preview"):
        cmd = commands.add_parser(name)
        cmd.add_argument("target", help="owner/repo or owner with --all")
        cmd.add_argument("--all", action="store_true", help="Scan all public non-fork repositories")
        if name == "preview":
            cmd.add_argument("--rules", default="config/rules.example.json")
    add_simulation_arguments(commands.add_parser("simulate", help="Simulate one scheduling round locally"))
    journal_parser = commands.add_parser("journal", help="Inspect the local simulation journal")
    journal_parser.add_argument("--db", type=Path, required=True)
    add_work_arguments(commands)
    add_service_arguments(commands)
    args = parser.parse_args()
    if handle_work(args, parser) or handle_service(args, parser):
        return
    if args.command == "journal":
        try:
            if not args.db.is_file():
                raise ValueError("Simulation journal does not exist")
            print(json.dumps({"mode": "simulation", "attempts": SimulationJournal(args.db).history()}, indent=2))
        except (ValueError, OSError, sqlite3.Error) as exc:
            parser.error(str(exc))
        return
    if args.command == "simulate":
        try:
            print(json.dumps(simulate_command(args), indent=2))
        except (ValueError, KeyError, OSError, sqlite3.Error) as exc:
            parser.error(str(exc))
        return
    if args.command not in ("issues", "preview"):
        parser.print_help()
        return
    token = os.environ.get("GITHUB_TOKEN")
    if args.all:
        if "/" in args.target:
            parser.error("--all expects an owner, not owner/repo")
        items = fetch_owner_issues(args.target, token)
    else:
        if args.target.count("/") != 1 or not all(args.target.split("/")):
            parser.error("target must be owner/repo unless --all is used")
        items = fetch_open_issues(*args.target.split("/"), token=token)
    if args.command == "preview":
        try:
            config = load_config(Path(args.rules))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        rules = [Rule(r["name"], r["status"], frozenset(r["required_tags"]), r["action"])
                 for r in config["rules"]]
        output = preview(items, rules)
        catalog = [{"name": r.name, "status": r.status, "required_tags": sorted(r.required_tags), "action": r.action}
                   for r in rules]
        print(json.dumps({"issues_scanned": len(items), "rules": catalog, "results": output}, indent=2))
        return
    else:
        output = [{"id": i.external_id, "status": i.status, "labels": sorted(i.tags), "title": i.title} for i in items]
    print(json.dumps({"issues_scanned": len(items), "results": output}, indent=2))


if __name__ == "__main__":
    main()
