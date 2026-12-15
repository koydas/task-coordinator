"""Offline tests for the GitHub issue adapter."""
import io
import json
from unittest.mock import patch

from task_coordinator.github import fetch_open_issues


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_issue_mapping_and_pull_request_filter() -> None:
    records = [
        {"number": 12, "state": "open", "labels": [{"name": "ai"}]},
        {"number": 13, "state": "open", "labels": [], "pull_request": {"url": "pr"}},
    ]
    with patch("task_coordinator.github.urlopen", return_value=Response(json.dumps(records).encode())):
        items = fetch_open_issues("koydas", "task-coordinator")
    assert len(items) == 1
    assert items[0].external_id == "koydas/task-coordinator#12"
    assert items[0].tags == frozenset({"ai"})
