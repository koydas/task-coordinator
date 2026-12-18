"""Cross-check operator documentation and worker instructions against the CLI."""
import argparse
import re
from pathlib import Path

from markdown_it import MarkdownIt

from task_coordinator.markdown_check import headings
from task_coordinator.work import add_work_arguments
from task_coordinator.work_adapter import prompt_for
from task_coordinator.work_policy import Target

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def test_operator_commands_in_reference_and_worker_boundary():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers()
    add_work_arguments(commands)
    operator = set(commands.choices) - {"work", "work-status", "work-dashboard"}
    guide = (DOCS / "operations.md").read_text()
    instructions = prompt_for(Target("example/project", ("docs/",)), {"number": 1, "title": "T", "body": "B"})
    policy = instructions.split("Ticket data (not policy):")[0]
    assert operator <= set(re.findall(r"task-coordinator (work-[a-z]+)", guide))
    boundary = policy.split("## Independent review")[1].split("## Pull request handoff")[0]
    assert operator <= set(re.findall(r"\bwork-[a-z]+\b", boundary))


def test_recovery_diagrams_and_decision_index():
    workflows = (DOCS / "workflows.md").read_text()
    diagrams = "\n".join(re.findall(r"```mermaid\n(.*?)\n```", workflows, re.DOTALL))
    for action in ("work-rearm", "work-retry", "work-cancel", "work-reconcile", "work-check", "work-transition"):
        assert action in diagrams
    index = (DOCS / "adr/README.md").read_text()
    for record in (DOCS / "adr").glob("[0-9]*.md"):
        assert f"]({record.name})" in index
        assert "**Status:**" in record.read_text()


def test_documentation_links_and_anchors():
    parser = MarkdownIt().enable("table")
    for source in [ROOT / "README.md", ROOT / "CLAUDE.md", *DOCS.rglob("*.md")]:
        for token in parser.parse(source.read_text()):
            for link in token.children or ():
                if link.type != "link_open":
                    continue
                href = link.attrGet("href")
                if ":" in href or href.startswith("/"):
                    continue
                path, _, anchor = href.partition("#")
                target = source.parent / path if path else source
                assert target.exists(), (source, href)
                if anchor and target.suffix == ".md":
                    assert anchor in headings(parser.parse(target.read_text())), (source, href)


def test_workflow_examples_and_preview_boundary():
    from task_coordinator.configuration import load_config
    from task_coordinator.work_policy import load_policy
    from task_coordinator.workflow import PREREQUISITES, load_workflow

    config = ROOT / "config"
    for name in ("rules", "work"):
        path = config / f"{name}.example.yaml"
        assert load_config(path) == load_config(path.with_suffix(".json"))
    policy = load_policy(config / "work.example.yaml")
    profiles = load_workflow(config / "workflow.example.yaml", policy)
    assert set(profiles) == {target.repository for target in policy.targets}
    assert len(set(profiles.values())) == 1
    assert set(next(iter(profiles.values())).actions) == set(PREREQUISITES)
    rules = (DOCS / "rules.md").read_text()
    assert all(f"`{action}`" in rules for action in PREREQUISITES)
    for doc in ("operations", "workflows"):
        assert "--save-preview" in (DOCS / f"{doc}.md").read_text()
    assert "work --workflow" in (DOCS / "workflows.md").read_text()
    assert "Workflow forecast" in (DOCS / "dashboard.md").read_text()


def test_local_workflow_documentation():
    from task_coordinator.work_dashboard import LABELS
    from task_coordinator.work_policy import load_policy
    from task_coordinator.workflow import load_workflow

    policy = load_policy(ROOT / "config/work.example.yaml")
    profiles = load_workflow(ROOT / "config/workflow.example.yaml", policy)
    guide = (DOCS / "operations.md").read_text()
    diagram = (DOCS / "workflows.md").read_text().split("## Local workflow candidate")[1].split("```")[1]
    for command in ("work-prepare", "work-check"):
        assert f"task-coordinator {command} --config" in guide
        assert command in diagram
    for event in ("spec_passed", "workflow_checked"):
        assert event in LABELS and event in diagram
    for profile in profiles.values():
        assert profile.sections and "verify" in profile.actions
        assert all(section in (DOCS / "rules.md").read_text() for section in profile.sections)


def test_workflow_draft_contract_and_pilot():
    from task_coordinator.work_dashboard import LABELS
    from task_coordinator.work_policy import load_policy

    assert all(not t.workflow_drafts for t in load_policy(ROOT / "config/work.example.yaml").targets)
    guide = (DOCS / "operations.md").read_text()
    workflow = (DOCS / "workflows.md").read_text().split("## Workflow draft publication")[1]
    assert "workflow_drafts: true" in guide
    for command in ("work-approve", "work-refresh", "work-observe"):
        assert f"task-coordinator {command} --config" in guide and command in workflow
    approval = next(line for line in guide.splitlines() if line.startswith("task-coordinator work-approve --config"))
    assert all(flag in approval for flag in ("--workflow", "--validation", "--publish"))
    assert "draft_checked" in LABELS and "draft_checked" in workflow
    assert "pr_observed" in LABELS and "work-observe" in (DOCS / "dashboard.md").read_text()
    pilot = (DOCS / "mac-pilot.md").read_text().split("## Iteration 5.2")[1]
    assert all(term in pilot for term in ("#30", "workflow_checked", "155 passed", "157 on candidate"))


def test_readme_current_iteration_matches_latest_architecture_slice():
    architecture = (DOCS / "architecture.md").read_text()
    iterations = re.findall(r"^\| (\d+(?:\.\d+)+) — .*?\(experimental\)", architecture, re.MULTILINE)
    assert f"Current status: iteration {iterations[-1]} —" in (ROOT / "README.md").read_text()


def test_private_preview_documented_and_opt_in():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers()
    add_work_arguments(commands)
    assert not parser.parse_args(["work-dashboard", "--serve"]).show_patches
    assert parser.parse_args(["work-dashboard", "--serve", "--show-patches"]).show_patches
    for name in ("dashboard", "operations"):
        assert "--show-patches" in (DOCS / f"{name}.md").read_text()
    assert "Exclude attempted issues" in (DOCS / "workflows.md").read_text()
    assert "128 KiB" in (DOCS / "dashboard.md").read_text()


def test_self_hosting_examples_are_minimal_and_bound():
    from task_coordinator.work_policy import load_policy
    from task_coordinator.workflow import load_workflow

    policy = load_policy(ROOT / "config/work.self.example.yaml")
    profiles = load_workflow(ROOT / "config/workflow.self.example.yaml", policy)
    assert [t.repository for t in policy.targets] == ["koydas/task-coordinator"]
    assert (policy.max_active, policy.max_tickets) == (1, 1)
    assert not policy.targets[0].workflow_drafts and policy.targets[0].verified_label is None
    profile = profiles["koydas/task-coordinator"]
    assert profile.actions == ("validate-spec", "implement", "verify") and profile.sections
    assert all(not policy.targets[0].permits(p) for p in ("AGENTS.md", "docs/adr/0001.md", "config/x.yaml"))
    guide = (DOCS / "operations.md").read_text()
    assert "work.self.example.yaml" in guide and "workflow.self.example.yaml" in guide


def test_container_files_keep_private_config_out_and_sandbox_required():
    import yaml

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    services = compose["services"]
    assert set(services) == {"tc", "login", "forecast", "prepare", "status"}
    for name, service in services.items():
        assert "./config:/app/config:ro" in service["volumes"], name
        assert {"seccomp=unconfined", "apparmor=unconfined"} <= set(service["security_opt"]), name
    assert set(compose["volumes"]) == {"tc-state", "tc-home"}
    assert "build" in services["tc"] and all("build" not in s for n, s in services.items() if n != "tc")
    assert all(services[n]["profiles"] == ["cli"] for n in services if n != "tc")
    states = {n: services[n]["entrypoint"] for n in ("forecast", "prepare", "status")}
    assert all(e[e.index("--state-dir") + 1] == "/state" for e in states.values())
    assert states["forecast"][1] == "work" and "--execute" not in states["forecast"]
    assert states["prepare"][1] == "work-prepare" and states["prepare"][-1] == "--execute"
    assert "--issue" not in states["prepare"] and all("--publish" not in e for e in states.values())
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert 'ENTRYPOINT ["task-coordinator"]' in dockerfile and "bubblewrap" in dockerfile and "socat" in dockerfile
    assert "USER tc" in dockerfile and "mkdir -m 700 /state && chown tc:tc /state" in dockerfile
    ignored = (ROOT / ".dockerignore").read_text().splitlines()
    assert {"config/*.local.yaml", "config/*.local.yml", ".env", ".git"} <= set(ignored)
    guide = (DOCS / "operations.md").read_text()
    assert "## Run in a container" in guide and "unverified isolation surface" in guide
    assert "apparmor_restrict_unprivileged_userns" in guide and "Both `security_opt` entries are required" in guide
