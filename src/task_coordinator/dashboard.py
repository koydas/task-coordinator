"""Render a completed GitHub issue preview as a static dashboard; no network or execution."""
import argparse
import html
import json
import re
from collections import defaultdict
from pathlib import Path

from task_coordinator.dashboard_style import DASHBOARD_CSS
from task_coordinator.site_shell import sk_css, sk_footer, sk_header

SITE = "task-coordinator"
ISSUE_ID = re.compile(r"([A-Za-z0-9-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)")


def validated_rows(report: dict) -> list[dict]:
    """Fail closed on an inconsistent report instead of displaying a partial scan as complete."""
    rows = report["results"]
    if not isinstance(rows, list) or type(report["issues_scanned"]) is not int:
        raise ValueError("Expected preview results and an integer issues_scanned")
    if report["issues_scanned"] != len(rows):
        raise ValueError("Preview count does not match rows")
    seen = set()
    for row in rows:
        key = row["id"]
        if not ISSUE_ID.fullmatch(key) or key in seen or row["status"] != "open":
            raise ValueError("Expected unique open GitHub issue references")
        seen.add(key)
        if row["suggested_actions"] != [match["action"] for match in row["matches"]]:
            raise ValueError("Suggested actions do not match rule results")
    return rows


def kpi(label: str, value: int, description: str, icon: str, percent: int | None = None) -> str:
    bar = f'<div class="bar"><span style="width:{percent}%"></span></div>' if percent is not None else ""
    return (f'<article class="card kpi"><div class="kpi-head"><span class="tile-icon" aria-hidden="true">{icon}</span>'
            f'{label}</div><span class="value">{value}</span>{bar}<p class="caption">{description}</p></article>')


def repository_rows(groups: dict[str, list[dict]]) -> str:
    """Only display public reference IDs and escaped preview data; never render agent output."""
    sections = []
    for repo, rows in sorted(groups.items()):
        count = sum(bool(row["matches"]) for row in rows)
        entries = []
        for row in sorted(rows, key=lambda item: (not bool(item["matches"]), item["id"])):
            match = ISSUE_ID.fullmatch(row["id"])
            assert match is not None
            number = match[2]
            url = f"https://github.com/{repo}/issues/{number}"
            flags = '<span class="match">Matched</span>' if row["matches"] else '<span class="unmatched">No match</span>'
            reasons = "".join(
                f'<p class="caption">{html.escape(m["action"])} · {html.escape(m["rule"])}'
                f' · {html.escape(m["reason"])}</p>' for m in row["matches"]
            )
            labels = html.escape(", ".join(row["labels"])) or "No labels"
            entries.append(f'<li><a href="{url}">Issue #{number}</a>{flags}<p class="caption">{labels}</p>{reasons}</li>')
        expanded = " open" if count else ""
        sections.append(f'<details class="repo"{expanded}><summary>{html.escape(repo)}'
                        f' · {count} matching / {len(rows)} open</summary><ul>{"".join(entries)}</ul></details>')
    return "".join(sections) or '<p class="caption">No open issues in the completed preview.</p>'


def render_dashboard(report: dict, as_of: str) -> str:
    rows = validated_rows(report)
    groups = defaultdict(list)
    for row in rows:
        groups[row["id"].split("#")[0]].append(row)
    count = len(rows)
    matches = sum(bool(row["matches"]) for row in rows)
    actions = sum(len(row["matches"]) for row in rows)
    ratio = round(100 * matches / count) if count else None
    coverage = f"{ratio}% match rate" if ratio is not None else "No issues to evaluate"
    kpis = [
        kpi("Open issues", count, "Discovered and evaluated", "≡"),
        kpi("Matching issues", matches, f"{count - matches} unmatched · {coverage}", "✓", ratio),
        kpi("Suggested actions", actions, "Rule matches, not execution attempts", "↗"),
        kpi("Repositories with issues", len(groups), "Only repositories represented in the report", "◇"),
    ]
    steps = [
        ("1. Discovery", count, "Open issues"),
        ("2. Rules", count, "Issues evaluated"),
        ("3. Suggestions", actions, "Actions proposed"),
        ("4. Execution", "—", "Not enabled"),
    ]
    flow = "".join(
        f'<article class="step{" pending" if value == "—" else ""}"><h3>{label}</h3>'
        f'<span class="value">{value}</span><p class="caption">{detail}</p></article>'
        for label, value, detail in steps
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Task Coordinator · Dashboard</title><style>{sk_css()}\n{DASHBOARD_CSS}</style></head>
<body>{sk_header(SITE)}<main>
<h1>Task Coordinator</h1><p class="lede">Multi-repository work coordination · read-only preview</p>
<div class="meta"><strong>Completed scan</strong><span>Observed {html.escape(as_of)} UTC</span>
<span>No actions executed</span></div>
<div class="kpis">{"".join(kpis)}</div>
<div class="overview"><section class="card"><h2>Coordination flow</h2><div class="flow">{flow}</div></section>
<section class="card"><h2>Quality &amp; reliability</h2>
<div class="check"><strong>Complete preview</strong><p class="caption">All returned items accounted for</p></div>
<div class="check"><strong>Read-only</strong><p class="caption">No external mutations or agents</p></div>
<div class="check"><strong class="unknown">Not implemented</strong><p class="caption">Scheduling, retries and runtime evidence</p></div>
</section></div>
<section class="items"><h2>Work items by repository</h2>{repository_rows(groups)}</section>
</main>{sk_footer(SITE)}</body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as-of", required=True, help="UTC time of completed preview")
    args = parser.parse_args()
    rendered = render_dashboard(json.loads(args.report.read_text(encoding="utf-8")), args.as_of)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "index.html").write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
