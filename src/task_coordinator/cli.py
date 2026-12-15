"""Read-only CLI: discover GitHub issues and preview configured actions."""
import argparse
import json
from pathlib import Path

from task_coordinator.core import Rule
from task_coordinator.github import fetch_open_issues
from task_coordinator.preview import preview


def main() -> None:
    """Fetch and optionally evaluate rules without executing actions."""
    parser = argparse.ArgumentParser(description="Task Coordinator (read-only)")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    commands = parser.add_subparsers(dest="command")
    issues = commands.add_parser("issues", help="List open GitHub issues")
    issues.add_argument("repository", help="GitHub owner/repository")
    check = commands.add_parser("preview", help="Preview actions without executing")
    check.add_argument("repository", help="GitHub owner/repository")
    check.add_argument("--rules", default="config/rules.example.json", help="JSON rules file")
    args = parser.parse_args()
    if args.command not in ("issues", "preview"):
        parser.print_help()
        return
    if args.repository.count("/") != 1 or not all(args.repository.split("/")):
        parser.error("repository must be owner/name")
    owner, name = args.repository.split("/")
    items = fetch_open_issues(owner, name)
    if args.command == "preview":
        raw = json.loads(Path(args.rules).read_text(encoding="utf-8"))
        rules = [Rule(r["name"], r["status"], frozenset(r["required_tags"]), r["action"])
                 for r in raw["rules"]]
        result = preview(items, rules)
    else:
        result = [{"id": item.external_id, "status": item.status, "labels": sorted(item.tags)}
                  for item in items]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
