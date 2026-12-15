"""Validate a completed GitHub preview before scheduling or public rendering."""
import hashlib
import json
import re

ISSUE_ID = re.compile(r"([A-Za-z0-9-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)")


def _strings(values: object) -> bool:
    return isinstance(values, list) and all(isinstance(v, str) for v in values)


def validated_rows(report: dict) -> list[dict]:
    """Validate and canonicalize copies of rows before any reservation or rendering."""
    rows = report["results"]
    if not isinstance(rows, list) or type(report["issues_scanned"]) is not int or len(rows) != report["issues_scanned"]:
        raise ValueError("Invalid preview count or results")
    seen = set()
    canonical_rows = []
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not ISSUE_ID.fullmatch(key) or row["status"] != "open":
            raise ValueError("Expected unique open GitHub issue references")
        # GitHub owner/repository names are case-insensitive. Keep labels and rules as supplied.
        key = key.lower()
        if key in seen:
            raise ValueError("Expected unique open GitHub issue references")
        seen.add(key)
        if not _strings(row["labels"]) or not _strings(row["suggested_actions"]):
            raise ValueError("Expected string labels and suggested actions")
        if row.get("title") is not None and not isinstance(row["title"], str):
            raise ValueError("Expected issue title to be a string")
        matches = row["matches"]
        if not isinstance(matches, list) or any(
            not isinstance(m, dict) or any(not isinstance(m.get(k), str) or not m[k]
                                           for k in ("rule", "action", "reason")) for m in matches
        ):
            raise ValueError("Invalid matching rule")
        if row["suggested_actions"] != [match["action"] for match in matches]:
            raise ValueError("Suggested actions do not match rule results")
        canonical_rows.append({**row, "id": key})
    return canonical_rows


def preview_digest(report: dict) -> str:
    """Stable digest of the report, associating it with the scheduling simulation."""
    validated_rows(report)
    return hashlib.sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
