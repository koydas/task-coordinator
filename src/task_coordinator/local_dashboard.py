"""Private operations view. Only the CLI preview writes the optional scan."""
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile

from task_coordinator.work_dashboard import render_work
from task_coordinator.work_journal import WorkJournal, read_history
from task_coordinator.work_policy import WorkPolicy


def save_preview(root: Path, policy: WorkPolicy, issues: list[str], *, plans: list[dict] | None = None) -> None:
    with NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as tmp:
        json.dump({"scanned": int(time.time()), "label": policy.ready_label, "issues": issues, "plans": plans,
                       "capacity": policy.max_active, "tickets": policy.max_tickets}, tmp)
    os.replace(tmp.name, root / "work-preview.json")


def stamp(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def queue(root: Path, rows: list[dict]) -> tuple[str, str]:
    seen = {row["issue"] for row in rows}
    busy = {row["target"]: row["state"] for row in rows if row["state"] in {"running", "unknown"}}
    running = sum(row["state"] == "running" for row in rows)
    heading = "<h2>Work queue</h2>"
    try:
        scan = json.loads((root / "work-preview.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "", heading + "<p>Queue and limits unavailable. Run work --save-preview.</p>"
    if not isinstance(scan["issues"], list) or not all(isinstance(i, str) for i in scan["issues"]):
        raise ValueError("Invalid preview")
    capacity = int(scan["capacity"])
    tickets = int(scan["tickets"])
    limits = (f"<div>Concurrency limit<b>{capacity}</b></div>"
              f"<div>Session limit<b>{tickets} {'ticket' if tickets == 1 else 'tickets'}</b></div>")
    if scan.get("plans") is not None:
        cards = []
        for entry in scan["plans"]:
            if entry["issue"] in seen:
                continue
            path = " → ".join(escape(action) for action in entry["actions"])
            decision = f"Next · {escape(entry['next'])}" if entry["next"] else escape(entry["reason"])
            cards.append(f"<li><b>{escape(entry['issue'])}</b> · {escape(entry['profile'])}"
                         f"<br><strong>{decision}</strong><br><small>{path}</small></li>")
        skipped = len(scan["plans"]) - len(cards)
        return limits, (f"<details><summary>Workflow forecast · {len(cards)} unattempted</summary>"
                        f"<p>Saved preview only · {stamp(scan['scanned'])} · {skipped} already in journal</p>"
                        "<small>Decisions at scan time only. No dispatch.</small>"
                        f"<ul>{''.join(cards)}</ul></details>")
    selected = set()
    items = []
    for issue in scan["issues"]:
        if issue in seen:
            continue
        repo = issue.split("#")[0]
        if repo in busy:
            reason = "Blocked · unknown outcome" if busy[repo] == "unknown" else "Waiting · repository busy"
        elif repo in selected:
            reason = "Waiting · one per repository"
        elif running + len(selected) >= capacity:
            reason = "Waiting · global capacity"
        elif len(selected) >= tickets:
            reason = "Waiting · session limit"
        else:
            reason = "Eligible for a new batch"
            selected.add(repo)
        items.append(f"<li>{escape(issue)} · {reason}</li>")
    return limits, (f"<details><summary>Work queue · {len(items)} unattempted</summary>Preview limit {capacity} concurrent / {tickets} per session"
            f"<p>Last saved scan {stamp(scan['scanned'])} · open + {escape(scan['label'])}</p>"
            "<small>Batch estimate only · worker liveness and remaining session budget unknown</small>"
            f"<ul>{''.join(items)}</ul></details>")


def reader(path: Path):
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    return closing(db)


def simulation(path: Path) -> str:
    with reader(path) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported simulation journal")
        rows = db.execute("SELECT work_item, action, state, lease_until, created_at "
                          "FROM simulation_attempts ORDER BY id DESC").fetchall()
    now = time.time()
    items = []
    active = 0
    for row in rows:
        state = row["state"]
        if state == "reserved":
            if row["lease_until"] <= now:
                state = "expired · pending recovery"
            else:
                active += 1
        items.append(f"<li>{escape(row['work_item'])} · {escape(row['action'])} · {escape(state)}"
                     f"<br><time>{stamp(row['created_at'])}</time></li>")
    return (f"<details><summary>Simulation only · {active} active leases · {len(items)} attempts</summary>"
            f"<ol>{''.join(items)}</ol></details>")


def page(root: Path, simulation_db: Path | None, *, cancel_path: str = "", show_patches: bool = False) -> str:
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise ValueError("Work state directory must be private (chmod 700)")
    with reader(root / "work.sqlite") as db:
        rows = read_history(db)
    limits, forecast = queue(root, rows)
    overview = '<nav><a href="">Refresh</a></nav><h1>Local operations</h1>'
    overview += f"<time>Journal read {stamp(int(time.time()))}</time>"
    below = f"<section>{forecast}</section>"
    if simulation_db:
        below += f"<section>{simulation(simulation_db)}</section>"
    return render_work(rows, overview=overview, cancel_path=cancel_path, limits=limits, below=below,
                       patch_root=root if show_patches else None)


def dashboard_server(root: Path, simulation_db: Path | None, route: str, *, allow_cancel: bool = False, show_patches: bool = False) -> ThreadingHTTPServer:
    cancel_path = route + "/cancel/" + secrets.token_urlsafe(24) if allow_cancel else ""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Keep the private URL out of request logs.

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or self.path != route:
                self.send_error(404)
                return
            try:
                body = page(root, simulation_db, cancel_path=cancel_path, show_patches=show_patches).encode()
                self.send_response(200)
            except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, OverflowError, AttributeError):
                body = b"Local data unavailable. Check journals, preview and permissions, then refresh."
                self.send_response(503)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "same-origin" if allow_cancel else "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

    class CancelHandler(Handler):
        def do_POST(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") != f"http://{host}"
                    or self.path != cancel_path or self.headers.get("Content-Type") != "application/x-www-form-urlencoded"
                    or self.headers.get("Transfer-Encoding")):
                self.send_error(403)
                return
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch("[0-9]{1,2}", size):
                self.send_error(400)
                return
            data = re.fullmatch(rb"attempt=([1-9][0-9]{0,17})", self.rfile.read(int(size)))
            if not data:
                self.send_error(400)
                return
            try:
                if not (root / "work.sqlite").is_file():
                    raise ValueError("Missing journal")
                WorkJournal(root).cancel(int(data[1]))
            except (ValueError, OSError, sqlite3.Error):
                self.send_error(409)
                return
            self.send_response(303)
            self.send_header("Location", route)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

    return ThreadingHTTPServer(("127.0.0.1", 0), CancelHandler if allow_cancel else Handler)


def serve_dashboard(root: Path, simulation_db: Path | None, *, allow_cancel: bool = False, show_patches: bool = False) -> None:
    route = "/" + secrets.token_urlsafe(24)
    mode = "queued cancellation enabled" if allow_cancel else "read-only"
    with dashboard_server(root, simulation_db, route, allow_cancel=allow_cancel, show_patches=show_patches) as server:
        if show_patches:
            mode += " with verified patch text"
        print(f"Private {mode} dashboard · http://127.0.0.1:{server.server_port}{route} · Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
