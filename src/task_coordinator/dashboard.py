"""Render a GitHub preview and optional local simulation without network or external execution."""
import argparse
import html
import json
from collections import Counter, defaultdict
from pathlib import Path

from task_coordinator.dashboard_style import DASHBOARD_CSS
from task_coordinator.github_preview import ISSUE_ID, preview_digest, validated_rows
from task_coordinator.site_shell import sk_css, sk_footer, sk_header

SITE = "task-coordinator"
REASONS = {
    "reserved": "Reserved",
    "conflicting_rules": "Conflicting rules",
    "work_item_active": "Work item active",
    "global_capacity": "Global capacity reached",
    "target_capacity": "Repository capacity reached",
    "attempt_limit": "Attempt limit reached",
    "already_reserved": "Already reserved",
    "already_simulated": "Already simulated",
}
STATES = {"reserved": "Reserved", "simulated_success": "Simulated", "lease_expired": "Lease expired"}


def esc(value: str) -> str:
    return html.escape(value)


def kpi(label: str, value: int, description: str, icon: str, color: str, percent: int | None = None) -> str:
    bar = f'<div class="bar"><span style="width:{percent}%"></span></div>' if percent is not None else ""
    return (f'<article class="card kpi"><div class="kpi-head"><span class="tile-icon {color}" aria-hidden="true">'
            f'{icon}</span>{label}</div><span class="value">{value}</span>{bar}<p class="caption">'
            f'{description}</p></article>')


def simulation_decisions(report: dict, simulation: dict | None) -> dict[str, dict]:
    if simulation is None:
        return {}
    if simulation.get("mode") != "simulation" or simulation.get("preview_digest") != preview_digest(report):
        raise ValueError("Simulation does not correspond to this preview")
    expected = {row["id"] for row in validated_rows(report) if row["matches"]}
    decisions = {}
    for decision in simulation["decisions"]:
        key, reason, state = decision["work_item"], decision["reason"], decision["state"]
        if key in decisions or reason not in REASONS or state not in {*STATES, "skipped"}:
            raise ValueError("Invalid simulation decision")
        if (reason == "reserved") != (state in STATES):
            raise ValueError("Inconsistent reservation state")
        decisions[key] = decision
    if decisions.keys() != expected:
        raise ValueError("Simulation does not account for every matching issue")
    return decisions


def issue_row(row: dict, decision: dict | None) -> str:
    match = ISSUE_ID.fullmatch(row["id"])
    assert match is not None
    repo, number = match.groups()
    title = f' <span>{esc(row["title"])}</span>' if row.get("title") else " Issue"
    url = f"https://github.com/{repo}/issues/{number}"
    labels = "".join(f"<span>{esc(label)}</span>" for label in row["labels"]) or '<p class="caption">No labels</p>'
    if decision and decision["reason"] == "reserved":
        flag = f'<span class="chip good">{STATES[decision["state"]]}</span>'
    elif decision:
        flag = f'<span class="chip warn">{REASONS[decision["reason"]]}</span>'
    elif row["matches"]:
        flag = '<span class="chip good">Eligible</span>'
    else:
        flag = '<span class="chip quiet">No matching rule</span>'
    reasons = "".join(
        f'<p class="caption">{esc(m["action"])} · {esc(m["rule"])}</p>' for m in row["matches"]
    )
    rule_details = "".join(f'<p class="caption">{esc(m["reason"])}</p>' for m in row["matches"])
    return (f'<div class="issue"><div><a href="{url}"><span class="issue-number">#{number}</span>{title}</a>'
            f'{rule_details}</div><div class="labels">{labels}</div><div class="issue-state">{flag}{reasons}</div></div>')


def repository_rows(groups: dict[str, list[dict]], decisions: dict[str, dict]) -> str:
    """Readable repository summaries; matched rows first, never hide unmatched issues."""
    sections = []
    for repo, rows in sorted(groups.items(), key=lambda pair: (
        -sum(bool(row["matches"]) for row in pair[1]), -len(pair[1]), pair[0],
    )):
        matching = sum(bool(row["matches"]) for row in rows)
        ratio = round(100 * matching / len(rows))
        entries = "".join(issue_row(row, decisions.get(row["id"]))
                          for row in sorted(rows, key=lambda item: (not bool(item["matches"]), item["id"])))
        sections.append(
            f'<details class="repo"><summary><span class="repo-name"><span class="repo-icon" aria-hidden="true">◇</span>'
            f'{esc(repo)}</span><span class="repo-num" aria-label="{len(rows)} open">{len(rows)}</span>'
            f'<span class="repo-num" aria-label="{matching} eligible">{matching}</span>'
            f'<span class="repo-bar repo-progress"><span class="bar"><span style="width:{ratio}%"></span></span>'
            f'{ratio}%</span><span class="chevron" aria-hidden="true">›</span></summary>'
            f'<div class="issues">{entries}</div></details>'
        )
    return "".join(sections) or '<p class="rules">No open issues in the completed preview.</p>'


def rules_panel(report: dict, matched: int, count: int) -> tuple[str, str]:
    rules = report.get("rules", [])
    lines = []
    for rule in rules:
        tags = ", ".join(rule["required_tags"]) or "any labels"
        lines.append(f'<strong>{esc(rule["name"])}</strong> · {esc(rule["status"])} · {esc(tags)}'
                     f' → {esc(rule["action"])}')
    conditions = f'<div class="rules">Configured: {" · ".join(lines)}</div>' if lines else ""
    notice = ('<div class="empty-note">No open issues match the current rules. '
              'The coordinator has no eligible work to schedule.</div>') if count and not matched else ""
    return notice, conditions


def simulation_panel(simulation: dict, decisions: dict[str, dict]) -> str:
    counts = Counter(d["state"] for d in decisions.values())
    reserved = sum(counts[state] for state in STATES)
    limits = simulation["limits"]
    for key in ("max_active", "max_per_target", "max_attempts"):
        if type(limits.get(key)) is not int or limits[key] < 1:
            raise ValueError("Invalid simulation limits")
    reasons = Counter(d["reason"] for d in decisions.values() if d["state"] == "skipped")
    badges = "".join(f'<span class="chip quiet">{REASONS[reason]} · {count}</span>'
                     for reason, count in sorted(reasons.items()))
    if counts["lease_expired"]:
        badges += f'<span class="chip warn">Expired simulated leases · {counts["lease_expired"]}</span>'
    cells = "".join(f'<div class="sim-cell"><strong>{value}</strong><p class="caption">{label}</p></div>'
                    for label, value in [("Reserved this round", reserved), ("Simulated completions", counts[
                        "simulated_success"]), ("Not reserved", counts["skipped"])])
    return (f'<section class="card simulation"><h2>Scheduling simulation</h2>'
            f'<p class="caption">This round only · WIP {limits["max_active"]} global / {limits["max_per_target"]}'
            f' per repository · {limits["max_attempts"]} attempts max</p>'
            f'<div class="sim-cells">{cells}</div><div class="reason-line">{badges}</div>'
            f'<p class="caption">No-op reservations and completions; no agent or external action ran.</p></section>')


def render_dashboard(report: dict, as_of: str, simulation: dict | None = None) -> str:
    rows = validated_rows(report)
    decisions = simulation_decisions(report, simulation)
    groups = defaultdict(list)
    for row in rows:
        groups[row["id"].split("#")[0]].append(row)
    count = len(rows)
    matches = sum(bool(row["matches"]) for row in rows)
    actions = sum(len(row["matches"]) for row in rows)
    ratio = round(100 * matches / count) if count else None
    coverage = f"{ratio}% match rate" if ratio is not None else "No issues to evaluate"
    kpis = [
        kpi("Open issues", count, "Discovered and evaluated", "≡", "blue"),
        kpi("Matching issues", matches, f"{count - matches} unmatched · {coverage}", "✓", "green", ratio),
        kpi("Suggested actions", actions, "Matching rules · not executions", "↗", "purple"),
        kpi("Repositories with issues", len(groups), "Repositories represented in this scan", "◇", "blue"),
    ]
    scheduled = sum(d["reason"] == "reserved" for d in decisions.values())
    steps = [("1. Discovery", count, "Open issues"), ("2. Rules", matches, "Matching issues"),
             ("3. Scheduling", scheduled if simulation is not None else "—", "Simulated reservations"
              if simulation is not None else "Not enabled"), ("4. Execution", "—", "Local only · not observed")]
    flow = "".join(f'<article class="step{" pending" if value == "—" else ""}"><h3>{label}</h3>'
                   f'<span class="value">{value}</span><p class="caption">{detail}</p></article>'
                   for label, value, detail in steps)
    notice, conditions = rules_panel(report, matches, count)
    panel = simulation_panel(simulation, decisions) if simulation is not None else ""
    readiness = "SQLite simulation" if simulation is not None else "Scheduling not implemented"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Task Coordinator · Dashboard</title><style>{sk_css()}\n{DASHBOARD_CSS}</style></head>
<body>{sk_header(SITE)}<main>
<header class="heading"><div><h1>Task Coordinator</h1><p class="lede">Multi-repository work coordination</p></div>
<div class="scan"><span class="chip good"><span class="dot"></span>Completed scan</span>
<span class="chip quiet">No actions executed</span><span class="caption">{esc(as_of)} UTC</span></div></header>
<div class="kpis">{"".join(kpis)}</div>
<div class="overview"><section class="card"><h2>Coordination flow</h2><div class="flow">{flow}</div></section>
<section class="card"><h2>Quality &amp; reliability</h2>
<div class="check"><span class="indicator">✓</span><div><strong>Complete preview</strong>
<p class="caption">All returned items accounted for</p></div></div>
<div class="check"><span class="indicator">✓</span><div><strong>Read-only externally</strong>
<p class="caption">No external mutations or agents</p></div></div>
<div class="check"><span class="indicator unknown">·</span><div><strong>{readiness}</strong>
<p class="caption">Local work evidence is private · not observed here</p></div></div></section></div>
{panel}
<section class="repositories"><div class="repo-heading"><div><h2>Work items by repository</h2>
<p class="caption">Matched issues first · expand a repository to inspect its work items</p></div>
<span class="chip quiet">{count} open · {matches} eligible</span></div>{notice}
<div class="repo-columns"><span>Repository</span><span>Open</span><span>Eligible</span>
<span class="repo-progress">Match rate</span><span></span></div>
{repository_rows(groups, decisions)}{conditions}</section>
</main>{sk_footer(SITE)}</body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--simulation", type=Path, help="Optional simulation output for the exact preview")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as-of", required=True, help="UTC time of completed preview")
    args = parser.parse_args()
    simulation = json.loads(args.simulation.read_text(encoding="utf-8")) if args.simulation else None
    rendered = render_dashboard(json.loads(args.report.read_text(encoding="utf-8")), args.as_of, simulation)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "index.html").write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
