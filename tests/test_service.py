"""Service supervision contracts: rendering, explicit start, and no path to autostart or publication."""
import argparse
import plistlib
import stat
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from task_coordinator import service

CONFIG = Path(__file__).resolve().parents[1] / "config/work.self.example.yaml"
TOOLS = {"claude": "/opt/bin/claude", "gh": "/opt/gh/gh", "git": "/usr/bin/git"}


def fake_which(name):
    return TOOLS.get(name)


def spec(tmp_path, **kwargs):
    return service.build_spec(CONFIG, tmp_path / "state", which=fake_which, python="/venv/bin/python", **kwargs)


def args(tmp_path, **kwargs):
    return argparse.Namespace(state_dir=tmp_path / "state", config=CONFIG, engine="claude", model=None,
                              follow=False, **kwargs)


def expected_definition(tmp_path, kind):
    if kind == "launchd":
        return tmp_path / "state" / f"{service.LABEL}.plist"
    return tmp_path / "xdg/systemd/user" / service.UNIT


class Recorder:
    """Stands in for launchctl/systemctl; reports the service as loaded after a start."""

    def __init__(self, loaded=False):
        self.calls, self.loaded = [], loaded

    def __call__(self, command, *, capture=True):
        self.calls.append(command)
        if command[:2] == ["launchctl", "print"] or command[:3] == ["systemctl", "--user", "is-active"]:
            return subprocess.CompletedProcess(command, 0 if self.loaded else 1, "", "")
        if "bootstrap" in command or command[-2:] == ["start", service.UNIT]:
            self.loaded = True
        if "bootout" in command or command[-2:] == ["stop", service.UNIT]:
            self.loaded = False
        return subprocess.CompletedProcess(command, 0, "", "")

    def verbs(self):
        return [c for c in self.calls if c[:2] != ["launchctl", "print"] and "is-active" not in c]


def test_command_is_local_patches_only_and_bounded_by_policy(tmp_path):
    built = spec(tmp_path)
    assert built.command[:5] == ("/venv/bin/python", "-m", "task_coordinator.cli", "work", "--execute")
    assert "--publish" not in built.command and "--once" not in built.command
    assert built.command[built.command.index("--config") + 1] == str(CONFIG.absolute())
    assert built.stop_timeout == 900 + service.STOP_MARGIN  # must outlast the agent timeout
    assert built.path.split(":")[:4] == ["/venv/bin", "/opt/bin", "/opt/gh", "/usr/bin"]
    local = spec(tmp_path, engine="ollama", model="qwen3-coder:30b")
    assert local.command[-4:] == ("--engine", "ollama", "--model", "qwen3-coder:30b")


def test_rejects_missing_host_tools_bad_policy_and_bad_backend(tmp_path):
    with pytest.raises(service.ServiceError, match="claude"):
        service.build_spec(CONFIG, tmp_path, which=lambda name: None if name == "claude" else "/bin/x")
    bad = tmp_path / "bad.yaml"
    bad.write_text("repositories: []\n")
    with pytest.raises(ValueError):
        service.build_spec(bad, tmp_path, which=fake_which)
    with pytest.raises(ValueError):
        service.build_spec(CONFIG, tmp_path, engine="ollama", which=fake_which)  # needs an explicit local model


def test_launchd_definition_restarts_failures_only_and_waits_for_the_drain(tmp_path):
    built = spec(tmp_path)
    data = plistlib.loads(service.render_launchd(built))
    assert data["KeepAlive"] == {"SuccessfulExit": False}  # a finished session is not restarted
    assert data["ExitTimeOut"] == built.stop_timeout and data["ThrottleInterval"] == service.RESTART_SECONDS
    assert data["ProgramArguments"] == list(built.command) and data["EnvironmentVariables"]["PATH"] == built.path
    assert not {"StartInterval", "StartCalendarInterval", "WatchPaths", "QueueDirectories"} & set(data)


def test_systemd_unit_cannot_be_enabled_and_signals_only_the_coordinator(tmp_path):
    built = service.Spec(("/v env/python", "-m", "x", "--model", '100%"q'), tmp_path, "/bin", 1200)
    text = service.render_systemd(built)
    assert "[Install]" not in text and "WantedBy" not in text
    assert "KillMode=mixed" in text and "TimeoutStopSec=1200" in text and "Restart=on-failure" in text
    assert '"/v env/python"' in text and '"100%%\\"q"' in text  # quoting survives spaces, % and quotes


@pytest.mark.parametrize("kind", ["launchd", "systemd"])
def test_install_writes_a_private_definition_and_never_starts(tmp_path, monkeypatch, kind, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    recorder = Recorder()
    with patch.object(service, "platform", return_value=kind), patch.object(service, "run", recorder), \
            patch.object(service.shutil, "which", fake_which):
        service.install(args(tmp_path))
    target = expected_definition(tmp_path, kind)
    assert target.is_file() and stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "state").stat().st_mode) == 0o700
    assert "LaunchAgents" not in str(target)
    assert not [c for c in recorder.verbs() if c[:2] == ["launchctl", "bootstrap"] or c[-2:] == ["start", service.UNIT]]
    assert "Not started" in capsys.readouterr().out
    assert not recorder.loaded


@pytest.mark.parametrize("kind", ["launchd", "systemd"])
def test_start_and_stop_are_explicit_and_refuse_a_second_instance(tmp_path, monkeypatch, kind):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    recorder = Recorder()
    with patch.object(service, "platform", return_value=kind), patch.object(service, "run", recorder), \
            patch.object(service.shutil, "which", fake_which):
        with pytest.raises(service.ServiceError, match="Not installed"):
            service.start(args(tmp_path))
        service.install(args(tmp_path))
        service.start(args(tmp_path))
        assert recorder.loaded
        with pytest.raises(service.ServiceError, match="already running"):
            service.start(args(tmp_path))
        with pytest.raises(service.ServiceError, match="stop it"):
            service.install(args(tmp_path))
        with pytest.raises(service.ServiceError, match="stop it"):
            service.uninstall(args(tmp_path))
        service.stop(args(tmp_path))
        assert not recorder.loaded
        service.uninstall(args(tmp_path))
    assert not expected_definition(tmp_path, kind).exists()


def test_refuses_an_unsupported_platform_and_a_shared_state_directory(tmp_path):
    with patch.object(service.sys, "platform", "win32"), pytest.raises(service.ServiceError, match="macOS"):
        service.platform()
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(service.ServiceError, match="private"):
        service.check_private(shared)


def test_a_missing_supervisor_command_is_a_clear_error():
    with pytest.raises(service.ServiceError, match="not found: no-such-supervisor"):
        service.run(["no-such-supervisor"])
