"""GitHub API pagination, owner filtering and PR exclusion."""
import io
import json
from unittest.mock import patch

from task_coordinator.github import fetch_open_issues, fetch_owner_issues


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def response(records: list[dict]) -> Response:
    return Response(json.dumps(records).encode())


def test_issue_mapping_and_pull_request_filter() -> None:
    records = [
        {"number": 12, "state": "open", "title": "Public issue title", "labels": [{"name": "ai"}]},
        {"number": 13, "state": "open", "labels": [], "pull_request": {"url": "pr"}},
    ]
    with patch("task_coordinator.github.urlopen", return_value=response(records)):
        items = fetch_open_issues("Koydas", "Task-Coordinator")
    assert len(items) == 1
    assert items[0].external_id == "koydas/task-coordinator#12"
    assert items[0].title == "Public issue title"


def test_owner_discovery_excludes_forks_and_archived() -> None:
    repos = [
        {"name": "active", "owner": {"login": "koydas"}, "private": False},
        {"name": "forked", "owner": {"login": "koydas"}, "private": False, "fork": True},
        {"name": "old", "owner": {"login": "koydas"}, "private": False, "archived": True},
        {"name": "secret", "owner": {"login": "koydas"}, "private": True},
        {"name": "unknown", "owner": {"login": "koydas"}},
    ]
    with patch("task_coordinator.github.urlopen", side_effect=[
        response(repos), response([{"number": 2, "state": "open", "labels": []}])
    ]) as mocked:
        items = fetch_owner_issues("koydas")
    assert [item.external_id for item in items] == ["koydas/active#2"]
    assert mocked.call_count == 2
