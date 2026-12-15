"""Read-only GitHub discovery with pagination; no write endpoints."""
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from task_coordinator.core import WorkItem


def _get_pages(url: str, token: str | None = None) -> list[dict]:
    """Read all pages; GitHub returns an empty list after the final page."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "task-coordinator"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    records: list[dict] = []
    page = 1
    while True:
        separator = "&" if "?" in url else "?"
        with urlopen(Request(f"{url}{separator}per_page=100&page={page}", headers=headers), timeout=15) as response:
            batch = json.load(response)
        records.extend(batch)
        if len(batch) < 100:
            return records
        page += 1


def fetch_open_issues(owner: str, repository: str, token: str | None = None) -> list[WorkItem]:
    """Fetch all open issues in one repository, excluding pull requests."""
    base = f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repository, safe='')}"
    target = f"{owner}/{repository}".lower()
    return [
        WorkItem("github", f"{target}#{r['number']}", r["state"],
                 frozenset(label["name"] for label in r.get("labels", [])), r.get("title"))
        for r in _get_pages(f"{base}/issues?state=open", token)
        if "pull_request" not in r
    ]


def fetch_owner_issues(owner: str, token: str | None = None) -> list[WorkItem]:
    """Scan all public non-archived repositories owned by a GitHub account."""
    url = f"https://api.github.com/users/{quote(owner, safe='')}/repos?type=owner&sort=full_name"
    repos = _get_pages(url, token)
    items: list[WorkItem] = []
    for repo in repos:
        if repo.get("private") is not False or repo.get("fork") or repo.get("archived") or repo.get("disabled"):
            continue
        if repo.get("owner", {}).get("login", "").lower() != owner.lower():
            continue
        items.extend(fetch_open_issues(owner, repo["name"], token))
    return items
