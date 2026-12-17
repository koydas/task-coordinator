"""Private local snapshot only. Never imported by the public Pages renderer."""
import hashlib
import os
import re
import stat
from collections import Counter
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from task_coordinator.specification import workflow_event
from task_coordinator.work_adapter import BASE_MOVED, BASH_DENIED

LABELS = {
    "superseded": "Superseded attempt",
    "queued": "Local retry queued · awaiting explicit execution",
    "claimed": "Retry started",
    "rearmed": "Local retry authorized",
    "cancelled": "Cancelled before dispatch",
    "reconciled": "Operator confirmed remote observation",
    "no_effect": "No remote effect observed",
    "spec_passed": "Specification structure checked",
    "draft_checked": "Workflow draft awaiting human approval",
    "pr_observed": "GitHub PR observed",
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


def verified_patch(root: Path, row: dict, evidence: dict) -> str:
    """Only embed a small verified diff from a fixed attempt directory, never a journal-supplied path.

    Any malformed or older evidence degrades to the notice instead of failing the whole page."""
    unavailable = "<small>Patch preview unavailable · inspect work-status</small>"
    try:
        directory = root / f"attempt-{int(row['id'])}"
        if directory.is_symlink():
            return unavailable
        if "original" in evidence:
            token = evidence.get("validation", "")
            if not isinstance(token, str) or not re.fullmatch("[a-f0-9]{32}", token):
                return unavailable
            directory /= f"validation-{token}"
        path = directory / "changes.patch"
        expected = evidence["binding"].get("patch_sha256")
        if directory.is_symlink() or path.is_symlink() or not path.is_file():
            return unavailable
        # O_NOFOLLOW closes the window between the symlink check and the open.
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return unavailable
            data = stream.read(131073)
        if len(data) > 131072 or hashlib.sha256(data).hexdigest() != expected:
            return unavailable
        return f"<details><summary>View verified patch</summary><pre>{escape(data.decode())}</pre></details>"
    except (OSError, UnicodeError, KeyError, TypeError, AttributeError, ValueError):
        return unavailable


def milestones(row, phase, events) -> list[tuple[str, bool]]:
    """Only report milestones evidenced by this generation."""
    state = row["state"]
    verified = phase in {"workflow_checked", "draft_checked"} or (
        state in {"running", "unknown", "draft_pr", "no_effect"} and any(e["phase"] == "approved" for e in events)
    )
    implemented = state in {"prepared", "draft_pr"} or any(e["phase"] == "validating" for e in events)
    stages = [("Specification", True), ("Implementation", implemented), ("Verification", verified)]
    if any(e["phase"] == "draft_checked" for e in events):
        stages.append(("Draft PR", state == "draft_pr"))
    return stages


def progress(stages: list[tuple[str, bool]]) -> str:
    return '<ol class="steps">' + "".join(
        f'<li class="{"done" if done else "pending"}">{"✓" if done else "○"} {name}</li>'
        for name, done in stages) + "</ol>"


def pipeline(current: list[tuple[int, str, list[tuple[str, bool]], str]]) -> str:
    """Summarize the newest workflow generation per issue from the same journal evidence as the cards."""
    if not current:
        return ""
    names = ["Specification", "Implementation", "Verification"]
    if any(len(stages) > 3 for _, _, stages, _ in current):
        names.append("Draft PR")
    rows = []
    for rank, issue, stages, label in sorted(current, key=lambda item: item[0]):
        done = dict(stages)
        cells = "".join(
            f'<td class="na" data-label="{name}">–<span class="sr"> not applicable</span></td>' if name not in done else
            f'<td class="{"done" if done[name] else "pending"}" data-label="{name}">{"✓" if done[name] else "○"}'
            f'<span class="sr"> {"confirmed" if done[name] else "not confirmed"}</span></td>' for name in names)
        rows.append(f'<tr class="{"alert" if rank == 0 else "normal"}"><th scope="row">{escape(issue)}</th>{cells}<td>{escape(label)}</td></tr>')
    head = "".join(f"<th>{name}</th>" for name in names)
    return (f'<section class="pipeline"><h2>Workflow progress · {len(current)} current</h2>'
            f'<div class="scroll"><table><thead><tr><th>Issue</th>{head}<th>Status</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')


def render_work(rows: list[dict], *, overview: str = "", cancel_path: str = "", limits: str = "",
                below: str = "", patch_root: Path | None = None) -> str:
    attempts = Counter(row["issue"] for row in rows)
    states = Counter(row["state"] for row in rows)
    repositories = {row["target"] for row in rows}
    latest = {row["issue"]: row["id"] for row in rows}
    cards = []
    current = []
    alerts = 0
    approvals = 0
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
            "draft_checked", "invalidated", "workflow_checked", "checked", "validation_failed", "validating", "interrupted"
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
        if phase in {"validation_failed", "interrupted", "invalidated"}:
            alert = True
        if check and (check.get("incomplete") or check.get("broken")):
            alert = True
        superseded = row["id"] != latest[row["issue"]]
        if superseded:
            alert = False
        elif phase in {"draft_checked", "validated"}:
            approvals += 1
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
            if event["phase"] == "pr_observed":
                runs = ", ".join(f"{key}: {count}" for key, count in sorted(data["checks"].items()))
                step += f" · {data['state']} · {data['head'][:10]} · {runs or 'no check runs'}"
                if not data["same_commit"]:
                    step += " · head differs from approved commit"
            if event["phase"] in {"workflow_checked", "draft_checked"}:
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
                "draft_checked": "Inspect the verified diff before work-approve with --workflow and --publish.",
                "invalidated": "Check again. For an advanced base use work-refresh with --workflow.",
                "prepared": "Inspect the patch before running work-check with --workflow.",
                "running": "Specification checked · implementation reserved",
                "queued": "Run work-retry with --workflow and --execute or cancel this attempt.",
                "interrupted": "Inspect the interrupted check before rerunning work-check with --workflow.",
            }.get(phase, action)
            summary = f"Profile · {escape(workflow['profile'])}" + (f"<br>{summary}" if summary else "")
            if phase == "running" and last.get("phase") == "approved":
                action = "Publication requested · do not retry"
            if phase == "prepared" and last.get("phase") == "approved":
                action = ("Base moved. Run work-refresh with --workflow before a new approval." if moved else
                          "Publication stopped before push. Inspect work-status and obtain a fresh check.")
            if phase == "draft_pr":
                url = row["artifact"]
                if re.fullmatch(rf"https://github\.com/{re.escape(row['target'])}/pull/[1-9][0-9]*", url, re.IGNORECASE):
                    summary += f'<br><a href="{escape(url)}" rel="noreferrer">PR #{url.split("/")[-1]}</a>'
                action = "Run work-observe to refresh GitHub evidence."
                if last.get("phase") == "pr_observed":
                    obs = last["evidence"]
                    seen = datetime.fromtimestamp(last["recorded"], UTC).strftime("%Y-%m-%d %H:%M UTC")
                    summary += f"<br>Observed {seen} · {escape(obs['state'])} · {escape(obs['head'][:10])}"
                    runs = ", ".join(f"{key}: {count}" for key, count in sorted(obs["checks"].items()))
                    summary += f"<br>GitHub checks · {escape(runs or 'no check runs')}"
                    if not obs["same_commit"]:
                        action = "Head changed. Prior verification does not cover this revision."
            if phase in {"workflow_checked", "draft_checked"}:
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
        if superseded:
            action = f"History only · superseded by attempt {int(latest[row['issue']])}"
            phase = "superseded"
        if patch_root and phase in {"draft_checked", "workflow_checked", "checked", "validated"}:
            evidence += verified_patch(patch_root, row, last["evidence"])
        stages = milestones(row, phase, events) if workflow else []
        if stages and not superseded:
            current.append((0 if alert else 1, row["issue"], stages, LABELS.get(phase, phase)))
        steps = progress(stages) if stages else ""
        budget = f"{attempts[row['issue']]} / 3 attempts"
        cards.append((2 if superseded else 0 if alert else 1, f'<article class="{"alert" if alert else "normal"}">'
                     f'<small>Attempt {escape(str(row["id"]))} · {escape(row["state"])}<span>{budget}</span></small>'
                     f'<h2>{escape(row["issue"])}</h2>{steps}<strong>{escape(LABELS.get(phase, phase))}</strong>'
                     f'<p>{message}</p><p>{summary}</p>' + (evidence or f'<ol>{"".join(history)}</ol>') + f'<p>{action}</p></article>'))
    cards.sort(key=lambda card: card[0])
    mode = "CANCEL QUEUED RETRIES ONLY" if cancel_path else "READ ONLY"
    footer = "" if overview else "Run work-dashboard again to refresh this snapshot."
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    metrics = (f'<div class="metrics"><div>Repositories<b>{len(repositories)}</b></div>'
               f'<div>Running<b>{states["running"]}</b></div><div>Queued<b>{states["queued"]}</b></div>'
               f'<div>Attention<b>{alerts}</b></div>{limits}</div>')
    caption = "Limits from saved scan · remaining session budget unknown" if limits else "Journal only"
    if patch_root:
        caption += " · private patch text enabled"
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Private work review</title>
<style>
body{background:#0b1321;color:#edf3fc;font:15px/1.5 system-ui;margin:auto;padding:24px 5vw;max-width:1050px}
h1{font-size:32px;letter-spacing:-1px;margin:4px 0}h2{font-size:21px;margin:10px 0 4px}
article,section,.metrics{background:#131f32;border:1px solid #293b53;border-radius:14px;margin:12px 0;overflow-wrap:anywhere}
article{padding:17px 24px;border-left:4px solid #62dbc4}
section{padding:18px 24px}article small span{float:right}p{margin:8px 0;color:#c1cee0}p:empty{display:none}
.alert{border-left-color:#ffbf68}.alert strong{color:#ffcb85}strong,.done,summary,a{color:#72e3c9}
summary,a{cursor:pointer;font-weight:600}nav{float:right}nav a{display:block;padding:7px 16px;border:1px solid #36506a;
border-radius:8px;text-decoration:none}time,small,footer,.metrics,.pending{color:#a8bcd4;font-size:13px}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:1px;background:#293b53;
overflow:hidden;margin-bottom:8px}.metrics div{background:#142137;padding:10px 16px}
.metrics b{display:block;color:#f4f8ff;font-size:22px;font-variant-numeric:tabular-nums}
.steps{display:flex;list-style:none;padding:0;gap:6px;margin:12px 0 14px;flex-wrap:wrap}
.steps li{flex:1 1 120px;border-top:3px solid #394c65;padding:8px 0 0;font-size:14px;font-weight:600;margin:0}
.steps .done{border-color:#50c9ae}li{margin:8px 0}ol,ul{padding-left:22px}
article details{margin:12px 0;border-top:1px solid #293b53;padding-top:12px}
.pipeline table{border-collapse:collapse;width:100%;font-size:14px}.scroll{overflow-x:auto}
.pipeline th,.pipeline td{padding:7px 8px;border-bottom:1px solid #293b53;text-align:center}
.pipeline th[scope],.pipeline td:last-child,.pipeline thead th:first-child,.pipeline thead th:last-child{text-align:left}
.pipeline thead th{color:#a8bcd4;font-size:12px;font-weight:600;overflow-wrap:normal}.pipeline .alert td:last-child{color:#ffcb85}.pending{color:#a8bcd4}.na{color:#5d7089}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
pre{background:#09101c;padding:14px;overflow:auto;max-height:420px;font-size:13px}
@media(max-width:620px){body{padding:22px 4vw}article,section{padding:16px}.metrics{grid-template-columns:1fr 1fr}
article small span{float:none;display:block}.steps{display:block}
.pipeline thead{display:none}.pipeline tr{display:flex;flex-wrap:wrap;gap:2px 14px;padding:8px 0;border-bottom:1px solid #293b53}
.pipeline th,.pipeline td{padding:0;border:0;text-align:left}.pipeline th[scope],.pipeline td:last-child{flex-basis:100%}
.pipeline td[data-label]::before{content:attr(data-label) " ";font-size:12px;color:#a8bcd4}.steps li{border-width:1px;padding:6px 0}}
</style><main><small>PRIVATE · REAL WORK · """ + mode + """</small>""" + (
        (overview or "<h1>Work review</h1>") + metrics + f"<small>{caption}</small>"
        + (f"<h2>Work review · {len(rows)}</h2>" if overview else "")
        + f"<small>{alerts} requiring attention · {states['running']} recorded running · {approvals} awaiting approval"
          + ("" if overview else f" · Snapshot {stamp}") + "</small>"
        + pipeline(current) + "".join(card for _, card in cards) + below + f"<footer>{footer}</footer></main></html>"
    )


def write_work_dashboard(root: Path, rows: list[dict]) -> Path:
    output = root / "work-dashboard.html"
    with NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as tmp:
        tmp.write(render_work(rows))
    os.replace(tmp.name, output)
    return output
