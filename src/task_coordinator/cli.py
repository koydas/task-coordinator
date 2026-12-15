"""Read-only command-line entry point for GitHub issue discovery."""
import argparse
import json

from task_coordinator.github import fetch_open_issues


def main() -> None:
    """List normalized open issues; never mutate GitHub."""
    parser = argparse.ArgumentParser(description="Task Coordinator (read-only)")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    commands = parser.add_subparsers(dest="command")
    issues = commands.add_parser("issues", help="List open GitHub issues")
    issues.add_argument("repository", help="GitHub owner/repository, e.g. koydas/task-coordinator")
    args = parser.parse_args()
    if args.command != "issues":
        parser.print_help()
        return
    if args.repository.count("/") != 1 or not all(args.repository.split("/")):
        parser.error("repository must be owner/name")
    owner, name = args.repository.split("/")
    records = fetch_open_issues(owner, name)
    print(json.dumps([
        {"id": item.external_id, "status": item.status, "labels": sorted(item.tags)}
        for item in records
    ], indent=2))


if __name__ == "__main__":
    main()
