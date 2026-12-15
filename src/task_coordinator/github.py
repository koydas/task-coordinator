"""Read-only GitHub issue discovery using the standard library."""
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from task_coordinator.core import WorkItem


def fetch_open_issues(owner: str, repository: str, token: str | None = None) -> list[WorkItem]:
    """Fetch first page of open issues; exclude pull requests; never write to GitHub."""
    url = f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repository, safe='')}/issues?state=open&per_page=100"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "task-coordinator"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=15) as response:
        records = json.load(response)
    return [
        WorkItem(
            source="github",
            external_id=f"{owner}/{repository}#{record['number']}",
            status=record["state"],
            tags=frozenset(label["name"] for label in record.get("labels", [])),
        )
        for record in records
        if "pull_request" not in record
    ]
