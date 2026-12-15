"""Read-only GitHub issue discovery and explainable rule simulation."""
import argparse
import json
import os
from pathlib import Path

from task_coordinator.core import Rule
from task_coordinator.github import fetch_open_issues, fetch_owner_issues
from task_coordinator.preview import preview


def main() -> None:
    """Inspect one repository or all public repositories owned by an account."""
    parser = argparse.ArgumentParser(description="Task Coordinator (read-only)")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    commands = parser.add_subparsers(dest="command")
    for name in ("issues", "preview"):
        cmd = commands.add_parser(name)
        cmd.add_argument("target", help="owner/repo or owner with --all")
        cmd.add_argument("--all", action="store_true", help="Scan all public non-fork repositories")
        if name == "preview":
            cmd.add_argument("--rules", default="config/rules.example.json")
    args = parser.parse_args()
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
        config = json.loads(Path(args.rules).read_text(encoding="utf-8"))
        rules = [Rule(r["name"], r["status"], frozenset(r["required_tags"]), r["action"])
                 for r in config["rules"]]
        output = preview(items, rules)
    else:
        output = [{"id": i.external_id, "status": i.status, "labels": sorted(i.tags)} for i in items]
    print(json.dumps({"issues_scanned": len(items), "results": output}, indent=2))


if __name__ == "__main__":
    main()
