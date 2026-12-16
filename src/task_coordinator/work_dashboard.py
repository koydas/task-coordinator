"""Private local snapshot only. Never imported by the public Pages renderer."""
import os
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from task_coordinator.specification import workflow_event
from task_coordinator.work_adapter import BASE_MOVED, BASH_DENIED

LABELS = {
    "queued": "Local retry queued · awaiting explicit execution",
    "claimed": "Retry started",
    "rearmed": "Local retry authorized",
    "cancelled": "Cancelled before dispatch",
    "reconciled": "Operator confirmed remote observation",
    "no_effect": "No remote effect observed",
    "spec_passed": "Specification structure checked",
    "workflow_checked": "Workflow candidate independently checked",
    "checked": "Local patch independently checked",
    "label_requested": "Label approved · awaiting confirmation",
    "label_confirmed": "Label confirmed",
    "labelled": "Verified label observed",
    "moved": "Default branch moved · fresh validation required",
    "blocked": "Publication blocked",
    "failed": "Attempt failed",
    "unknown": "Outcome unknown · reconcile before retry",
    "validating": "Checking patch",
    "interrupted": "Validation interrupted",
    "validation_failed": "Validation failed",
    "invalidated": "Evidence changed · approval disabled",
    "validated": "Awaiting human approval",
    "approved": "Publication requested",
    "draft_pr": "Draft created",
    "prepared": "Local patch prepared",
    "running": "Attempt in progress",
    "no_changes": "No changes",
}


def render_work(rows: list[dict], *, overview: str = "", cancel_path: str = "") -> str:
    cards = []
    alerts = 0
    for row in reversed(rows):
        events = row.get("reviews", [])
        last = events[-1] if events and events[-1]["phase"] != "markdown" else {}
        checks = [e["evidence"] if e["phase"] == "markdown" else e["evidence"].get("markdown") for e in events]
        check = next((item for item in reversed(checks) if item), None)
        summary = ""
        if check:
            summary = "Independent Markdown check incomplete" if check.get("incomplete") else (
                f"Independent Markdown check · checked {int(check['checked'])} · {int(check['broken'])} broken"
            )
        phase = last.get("phase", row["state"]) if row["state"] == "blocked" else row["state"]
        if row["state"] == "prepared" and last.get("phase") in {
            "workflow_checked", "checked", "validation_failed", "validating", "interrupted"
        }:
            phase = last["phase"]
        if phase == "approved":
            phase = "blocked"
        moved = row["detail"] == BASE_MOVED
        if moved and phase == "blocked":
            phase = "moved"
        denied = BASH_DENIED in (row["detail"] or "") or any(
            e["phase"] == "validated" and "original" not in e["evidence"] for e in events
        )
        alert = row["state"] in {"blocked", "failed", "unknown"} or (denied and row["state"] == "prepared")
        if phase in {"validation_failed", "interrupted"}:
            alert = True
        if check and (check.get("incomplete") or check.get("broken")):
            alert = True
        alerts += int(alert)
        message = "Bash permission denied · review skipped checks" if denied else ""
        if moved:
            message = (message + " · " if denied else "") + "Default branch moved. Fresh approval required."
        if row["state"] == "draft_pr" and denied:
            message = "Bash permission denied · human approval recorded"
        history = []
        for event in events:
            if event["phase"] == "markdown":
                continue
            data = event["evidence"]
            stamp = datetime.fromtimestamp(event["recorded"], UTC).strftime("%H:%M UTC")
            counts = " / ".join(map(str, data.get("counts", [])))
            results = f" · tests (base / patch) {counts}" if counts else ""
            step = f" · {data['step']}" if "step" in data else ""
            if event["phase"] in {"spec_passed", "rearmed"} and data.get("workflow"):
                spec = data["workflow"]
                step += f" · {spec['profile']} · sections: {', '.join(spec['sections'])}"
            if event["phase"] == "workflow_checked":
                step += f" · tree {data['binding']['tree'][:10]}"
            if event["phase"] == "rearmed":
                step += f" · previous attempt {data['previous']}"
            if data.get("label"):
                step += f" · {data['label']}"
            if data.get("observed"):
                step += f" · {data['observed']}"
            if data.get("new_base"):
                step += f" · base {data['new_base'][:10]}"
            label = LABELS.get(event["phase"], event["phase"])
            history.append(f"<li><time>{stamp}</time> {escape(label + step + results)}</li>")
        action = {
            "moved": "Run work-refresh on this attempt. Inspect the new diff before approving.",
            "validated": "Review the exact patch and evidence in work-status before approval.",
            "validation_failed": "Inspect the private validation logs. Publication remains disabled.",
            "blocked": "Inspect work-status and the local trace before acting.",
            "unknown": "Inspect the remote effect with work-status and GitHub. Use work-reconcile. Do not retry.",
            "queued": "Run work-retry explicitly or cancel the queued attempt.",
            "workflow_checked": "Local verification complete at check time. No label or publication authorized.",
            "checked": "Review work-status for the check ID. No publication authorized.",
        }.get(phase, "")
        workflow = workflow_event(row)
        if workflow:
            action = {
                "prepared": "Inspect the patch before running work-check with --workflow.",
                "running": "Specification checked · implementation reserved",
                "queued": "Run work-retry with --workflow and --execute or cancel this attempt.",
                "interrupted": "Inspect the interrupted check before rerunning work-check with --workflow.",
            }.get(phase, action)
            summary = f"Profile · {escape(workflow['profile'])}" + (f"<br>{summary}" if summary else "")
            if phase == "workflow_checked":
                base_count, patch_count = last["evidence"]["counts"]
                summary += f"<br>Independent tests · {int(base_count)} base / {int(patch_count)} candidate"
        evidence = ""
        if overview:
            started = datetime.fromtimestamp(row["started"], UTC).strftime("%Y-%m-%d %H:%M UTC")
            artifact = " · Artifact recorded" if row["artifact"] else ""
            evidence = (f"<details><summary>Attempt details</summary>Started {started}{artifact}"
                        f"<p>{escape(row['detail'] or '')}</p><ol>{''.join(history)}</ol></details>")
        if cancel_path and phase == "queued":
            evidence += (f'<form method="post" action="{escape(cancel_path)}">'
                         f'<button name="attempt" value="{int(row["id"])}">Cancel queued retry</button></form>')
        cards.append(f'<article class="{"alert" if alert else "normal"}">'
                     f'<small>Attempt {escape(str(row["id"]))} · {escape(row["state"])}</small>'
                     f'<h2>{escape(row["issue"])}</h2><strong>{escape(LABELS.get(phase, phase))}</strong>'
                     f'<p>{message}</p><p>{summary}</p>' + (evidence or f'<ol>{"".join(history)}</ol>') + f'<p>{action}</p></article>')
    mode = "CANCEL QUEUED RETRIES ONLY" if cancel_path else "READ ONLY"
    footer = "" if overview else "Run work-dashboard again to refresh this snapshot."
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Private work review</title>
<style>
body{background:#0e1726;color:#eef4fa;font:16px/1.55 system-ui;margin:auto;padding:5vw;max-width:850px}
article{background:#18263b;border:1px solid #35465d;border-left:5px solid #68d7bd;border-radius:12px;
padding:22px 26px;margin:22px 0;overflow-wrap:anywhere}
.alert{border-left-color:#ffbf68}.alert strong{color:#ffcb85}strong{color:#68d7bd}
summary,a{color:#68d7bd;cursor:pointer}summary{font-weight:600}p:empty{display:none}
section{padding:18px;background:#18263b;border-radius:12px;overflow-wrap:anywhere;margin:20px 0}
li{margin:8px 0}section h2{margin-top:0}nav{float:right}
time,small{color:#a7bdd7;letter-spacing:.05em}time{margin-right:12px}h2{margin:6px 0}ol{padding-left:20px}
</style><main><small>PRIVATE · REAL WORK · """ + mode + """</small>""" + overview + """<h1>Work review</h1>""" + (
        f"<p>{alerts} requiring attention · {len(rows)} total · Snapshot {stamp}</p>"
        + "".join(cards) + f"<footer>{footer}</footer></main></html>"
    )


def write_work_dashboard(root: Path, rows: list[dict]) -> Path:
    output = root / "work-dashboard.html"
    with NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as tmp:
        tmp.write(render_work(rows))
    os.replace(tmp.name, output)
    return output
