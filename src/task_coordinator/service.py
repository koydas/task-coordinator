"""Operator-only supervision of one explicit local work session (launchd on macOS, systemd --user on Linux).

Installing writes a definition and never starts it. Starting is a separate explicit action, the
definition can never be enabled for login or boot, and it always runs `work --execute` without
`--publish`: the supervised session prepares local patches only.
"""
import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from task_coordinator.agent_backend import AgentBackend
from task_coordinator.work import DEFAULT_STATE
from task_coordinator.work_policy import load_policy

LABEL = "io.task-coordinator.work"
UNIT = "task-coordinator-work.service"
TOOLS = ("claude", "gh", "git")
STOP_MARGIN = 300  # clone, checks and recording after the agent timeout
RESTART_SECONDS = 300


class ServiceError(ValueError):
    """A safe operator-facing message."""


@dataclass(frozen=True)
class Spec:
    command: tuple[str, ...]
    state_dir: Path
    path: str
    stop_timeout: int


def platform() -> str:
    if sys.platform == "darwin":
        return "launchd"
    if sys.platform.startswith("linux"):
        return "systemd"
    raise ServiceError("Service supervision supports macOS (launchd) and Linux (systemd --user)")


def run(args: list[str], *, capture: bool = True) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=capture, text=True, check=False)
    except FileNotFoundError:
        raise ServiceError(f"Required command not found: {args[0]}") from None


def build_spec(config: Path, state_dir: Path, engine: str = "claude", model: str | None = None, *,
               which=shutil.which, python: str = sys.executable) -> Spec:
    policy = load_policy(config)  # reject an invalid policy at install time, not at 3 a.m.
    AgentBackend(engine, model)
    found = {tool: which(tool) for tool in TOOLS}
    if missing := [tool for tool, location in found.items() if not location]:
        raise ServiceError(f"Install and authenticate on this host first: {', '.join(missing)}")
    dirs = [str(Path(python).parent), *(str(Path(location).parent) for location in found.values()),
            "/usr/local/bin", "/usr/bin", "/bin"]
    path = ":".join(dict.fromkeys(dirs))
    command = [python, "-m", "task_coordinator.cli", "work", "--execute",
               "--config", str(config.expanduser().absolute()), "--state-dir", str(state_dir)]
    if engine != "claude":
        command += ["--engine", engine]
    if model:
        command += ["--model", model]
    return Spec(tuple(command), state_dir, path, policy.timeout_seconds + STOP_MARGIN)


def log_path(state_dir: Path) -> Path:
    return state_dir / "service.log"


def definition_path(state_dir: Path) -> Path:
    if platform() == "launchd":
        return state_dir / f"{LABEL}.plist"  # outside LaunchAgents: nothing loads it at login
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "systemd/user" / UNIT


def render_launchd(spec: Spec) -> bytes:
    log = str(log_path(spec.state_dir))
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": list(spec.command),
        "WorkingDirectory": str(spec.state_dir),
        "EnvironmentVariables": {"PATH": spec.path},
        "RunAtLoad": True,  # applies only to an explicit launchctl bootstrap
        "KeepAlive": {"SuccessfulExit": False},  # restart a failure, not a finished session
        "ThrottleInterval": RESTART_SECONDS,
        "ExitTimeOut": spec.stop_timeout,  # SIGTERM drains the running attempt before SIGKILL
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "ProcessType": "Background",
    })


def systemd_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def render_systemd(spec: Spec) -> str:
    return "\n".join([
        "[Unit]",
        "Description=Task Coordinator local work session (local patches, no publication)",
        "",
        "[Service]",  # no [Install] section: it cannot be enabled for login or boot
        "Type=simple",
        f"WorkingDirectory={systemd_quote(str(spec.state_dir))}",
        f"Environment={systemd_quote('PATH=' + spec.path)}",
        "ExecStart=" + " ".join(systemd_quote(part) for part in spec.command),
        "Restart=on-failure",
        f"RestartSec={RESTART_SECONDS}",
        "KillMode=mixed",  # SIGTERM the coordinator only; it drains, then SIGKILL after the timeout
        f"TimeoutStopSec={spec.stop_timeout}",
        "",
    ])


def launchd_target() -> str:
    return f"gui/{os.getuid()}/{LABEL}"


def is_loaded() -> bool:
    if platform() == "launchd":
        return run(["launchctl", "print", launchd_target()]).returncode == 0
    return run(["systemctl", "--user", "is-active", "--quiet", UNIT]).returncode == 0


def check_private(state_dir: Path) -> None:
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if state_dir.is_symlink() or state_dir.stat().st_mode & 0o077:
        raise ServiceError("Work state directory must be private (chmod 700)")


def install(args: argparse.Namespace) -> None:
    state_dir = args.state_dir.expanduser().absolute()
    kind = platform()
    spec = build_spec(args.config, state_dir, args.engine, args.model)
    check_private(state_dir)
    if is_loaded():
        raise ServiceError("The service is running; stop it before reinstalling")
    target = definition_path(state_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = render_launchd(spec) if kind == "launchd" else render_systemd(spec).encode()
    target.write_bytes(data)
    target.chmod(0o600)
    if kind == "systemd":
        run(["systemctl", "--user", "daemon-reload"])
    policy = load_policy(args.config)
    print(f"Installed {target}\nNot started. It runs `work --execute` without --publish: local patches for "
          f"{', '.join(t.repository for t in policy.targets)}, polling every {policy.poll_seconds}s, then exits "
          f"after {policy.max_tickets} ticket(s).\nStart: task-coordinator service start --state-dir {state_dir}")


def start(args: argparse.Namespace) -> None:
    target = definition_path(args.state_dir.expanduser().absolute())
    if not target.is_file():
        raise ServiceError("Not installed: run `task-coordinator service install` first")
    if is_loaded():
        raise ServiceError("The service is already running")
    command = (["launchctl", "bootstrap", f"gui/{os.getuid()}", str(target)] if platform() == "launchd"
               else ["systemctl", "--user", "start", UNIT])
    result = run(command)
    if result.returncode:
        raise ServiceError(f"Start failed: {(result.stderr or result.stdout).strip()[:300]}")
    print("Started. It stops by itself after its ticket budget; a reboot or logout does not restart it.")


def stop(args: argparse.Namespace) -> None:
    command = (["launchctl", "bootout", launchd_target()] if platform() == "launchd"
               else ["systemctl", "--user", "stop", UNIT])
    if not is_loaded():
        print("Not running.")
        return
    print("Stopping: the running attempt, if any, finishes and is recorded first.")
    result = run(command)
    if result.returncode:
        raise ServiceError(f"Stop failed: {(result.stderr or result.stdout).strip()[:300]}")
    print("Stopped." if not is_loaded() else "Still draining; check `service status`.")


def status(args: argparse.Namespace) -> None:
    if not is_loaded():
        print("Not running. Attempts: task-coordinator work-status --state-dir "
              f"{args.state_dir.expanduser().absolute()}")
        return
    if platform() == "launchd":
        lines = run(["launchctl", "print", launchd_target()]).stdout.splitlines()
        wanted = ("state =", "pid =", "last exit code =", "runs =")
        print("\n".join(line.strip() for line in lines if line.strip().startswith(wanted)) or "Running.")
    else:
        print(run(["systemctl", "--user", "show", "-p", "ActiveState,SubState,MainPID,NRestarts", UNIT]).stdout.strip())


def logs(args: argparse.Namespace) -> None:
    state_dir = args.state_dir.expanduser().absolute()
    if platform() == "launchd":
        command = ["tail", "-n", "100", *(["-f"] if args.follow else []), str(log_path(state_dir))]
    else:
        command = ["journalctl", "--user", "-u", UNIT, "-n", "100", *(["-f"] if args.follow else [])]
    try:
        run(command, capture=False)
    except KeyboardInterrupt:
        pass


def uninstall(args: argparse.Namespace) -> None:
    if is_loaded():
        raise ServiceError("The service is running; stop it first")
    target = definition_path(args.state_dir.expanduser().absolute())
    if target.is_file():
        target.unlink()
        if platform() == "systemd":
            run(["systemctl", "--user", "daemon-reload"])
    print("Uninstalled. The journal and attempts in the state directory are untouched.")


def add_service_arguments(commands) -> None:
    service = commands.add_parser("service", help="Install and control a supervised local work session")
    actions = service.add_subparsers(dest="service_command", required=True)
    for name, handler in (("install", install), ("start", start), ("stop", stop), ("status", status),
                          ("logs", logs), ("uninstall", uninstall)):
        action = actions.add_parser(name)
        action.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
        action.set_defaults(service_handler=handler)
        if name == "install":
            action.add_argument("--config", type=Path, required=True)
            action.add_argument("--engine", choices=("claude", "ollama"), default="claude")
            action.add_argument("--model")
        if name == "logs":
            action.add_argument("--follow", action="store_true")


def handle_service(args: argparse.Namespace, parser: argparse.ArgumentParser) -> bool:
    if args.command != "service":
        return False
    try:
        args.service_handler(args)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    return True

