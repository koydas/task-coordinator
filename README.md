# task-coordinator

**Provider-independent, rule-driven coordination of work items and agent operations.**

Task Coordinator is a lightweight, declarative orchestration service intended to discover work across repositories and work-item providers, determine eligible actions, schedule them within explicit limits, delegate execution to interchangeable adapters, and retain an audit trail. External systems remain the source of truth for work-item business state.

Software development is a reference use case, not a built-in pipeline. The lessons from [Autonomous Dev Loop](https://github.com/koydas/autonomous-dev-loop) inform the reliability boundaries, but ADL is neither a dependency nor a feature-parity target.

> **Current status: iteration 5.3.1 — [private dashboard and verified patch previews](docs/dashboard.md#journal-first-review).** Install or refresh the worker dependencies with `python -m pip install -e ".[work]"` or the development setup below. See [worker checks](docs/operations.md#worker-checks). **Local work remains experimental.** Discovery, rule preview, durable simulation and public Pages remain available. A separate explicitly enabled foreground worker can delegate scoped tickets to Claude Code (Claude or explicitly selected local Ollama model), prepare local patches and optionally publish draft PRs. The [macOS pilots](docs/mac-pilot.md) exercised legacy [draft publication](https://github.com/koydas/repo-orchestrator/pull/29) and 5.2 local workflow checks. Workflow draft publication has only been tested offline. Full sandbox isolation remains unverified.

## Development

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
ruff check .
task-coordinator --version
task-coordinator issues koydas/task-coordinator
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
task-coordinator simulate --report preview.json --db coordinator-sim.sqlite
task-coordinator journal --db coordinator-sim.sqlite
```

The preview performs read-only discovery and rule matching. The simulation reserves local no-op attempts in SQLite and applies concurrency and attempt limits. Neither starts an agent or changes GitHub. Set `GITHUB_TOKEN` optionally for authenticated requests.

## Working with Task Coordinator

On a Mac with Python 3.11+, Git, authenticated GitHub CLI and Claude Code 2.1.345+ (authenticated for the default Claude engine):

```bash
cp config/work.example.json config/work.local.json
# Edit the exact repository allowlist and allowed paths before enabling execution.
task-coordinator work                            # read-only plan
task-coordinator work --execute --once           # one bounded batch, local patches
task-coordinator work --execute --publish        # bounded session, draft PRs
task-coordinator work-status
```

To run an installed Qwen model with Ollama instead of your Claude subscription,
start the local Ollama server, check `ollama list` and use its exact local tag
(the tag below is illustrative):

```bash
task-coordinator work --execute --once --engine ollama --model qwen3-coder:30b
```

Ollama runs one agent at a time regardless of configured global capacity. The
worker does not pull models, switch engines or retry with a paid provider.
Disable Ollama cloud features for a strictly local inference setup; see the
[operating guide](docs/operations.md).

Create/refine a ticket in GitHub, then apply the configured readiness label (default `ai-ready`) to eligible work. The local config and explicit flags authorize execution; the label alone does not. Review draft PRs and merge manually. Run `task-coordinator work-dashboard` for a [private snapshot](docs/dashboard.md#private-work-snapshot) of work requiring attention.

### Unattended local patches

`task-coordinator service install --config config/work.local.yaml` writes a launchd (macOS) or `systemd --user` (Linux) definition for a supervised `work --execute` session. It does not start it. `service start` does, and the session prepares **local patches only**, stops after its ticket budget and never restarts at login or boot. See [running as a service](docs/operations.md#run-as-a-supervised-service) and [ADR-0018](docs/adr/0018-supervised-local-work-session.md).

### Operator decisions after an attempt

Read `task-coordinator work-status` first. The attempt ID belongs to the local journal. One GitHub issue can have several attempts.

| Observation | Next action | What changes |
| --- | --- | --- |
| Outcome unknown | [Confirm the observed effect](docs/operations.md#confirm-an-uncertain-outcome) with `work-reconcile` | A matching GitHub observation releases the repository without repeating the write. |
| Eligible terminal attempt | [Queue a retry](docs/operations.md#queue-and-cancel-a-local-retry) with `work-rearm` | The journal keeps the old evidence and returns a new ID. |
| Queued retry | Choose `work-retry --execute` or `work-cancel` with the new ID | Run one local attempt or cancel before dispatch. Both count toward the three-attempt limit. |
| Local patch prepared | [Compare the base and patch](docs/operations.md#verify-a-local-patch-and-approve-a-label) with `work-check` | Record test evidence and a check ID. The patch stays local. |
| Latest local check passed | Review the evidence and explicitly approve `work-transition` | Add the preconfigured GitHub label. This is disabled by default. |

See the [decision diagrams](docs/workflows.md#operator-recovery) and [ADR-0012](docs/adr/0012-operator-recovery.md).

If Bash denials blocked a draft, [validate and approve the retained patch](docs/operations.md#recover-a-blocked-draft) without invoking Claude again. `work-validate` compares selected pytest suites on the base and patch. Only a separate `work-approve --validation … --publish` can release that blocked draft. A local-only prepared ticket is not automatically reattempted for publication; use a separate ticket for the first live publishing test.

If the default branch advances before push, [run `work-refresh`](docs/operations.md#refresh-after-the-default-branch-moves) to reapply the original diff and test it on the new base. Review the new patch and approve its new validation ID separately. The [Mac incident report](docs/mac-pilot.md#incident--main-advanced-after-approval) shows why even an identical diff needs new approval.

### Draft pull requests

Task Coordinator reads the target's [PR template and contribution conventions](docs/operations.md#draft-titles-and-descriptions) from the pinned base. If fields are missing, it builds a title from the issue and describes the changed files. Approved drafts report the independent base and candidate test counts. Direct drafts state when independent results are unavailable.

For example, the [#29 replay](docs/mac-pilot.md#incident-involving-a-generic-title-and-missing-test-evidence) generated `docs(m4): specify the first read-only remediation plan for D2 (#13)` and reported 155 base tests and 157 candidate tests passed.

See [operating guide](docs/operations.md) for the current CLI and the target daily workflow.

## Local workflow candidates

[Prepare and check one issue](docs/operations.md#prepare-and-check-one-workflow-issue) with a trusted YAML profile. The operator runs `work-prepare` with explicit execution, inspects the retained patch, then runs `work-check --workflow` with trusted tests. By default the patch stays local. To [publish and observe a workflow draft](docs/operations.md#approve-and-observe-a-workflow-draft), configure the target and profile before preparation, then explicitly approve the verified revision. No workflow check authorizes a label.

## Private workflow forecast

Use [YAML profiles](config/workflow.example.yaml) with `work --workflow` to preview a path across authorized repositories. The [operator guide](docs/operations.md#forecast-a-workflow) shows how to save the forecast for the private dashboard. This mode rejects execution and publication. Existing JSON defaults remain supported.

## Dashboard

The [GitHub Pages dashboard](https://koydas.github.io/task-coordinator/) publishes the latest complete public GitHub preview. It shows discovered issues, matching rules, suggested actions and one simulated scheduling round using a fresh temporary journal per build. Issue titles, eligibility and labels are visible in the repository breakdown. It never represents simulated outcomes as real executions. GitHub Pages must use GitHub Actions as its source.

See [dashboard guide](docs/dashboard.md) for offline rendering and publication. GitHub Pages is intentionally separate from the [private local dashboard](docs/dashboard.md#local-operations). Run `task-coordinator work-dashboard --serve` to inspect local journals. Add `--allow-cancel` only to let an operator cancel queued retries from the private page. Keep the URL secret.

## Design constraints

- One coordinator can serve multiple explicitly authorized repositories and work-item providers; no coordinator workflow installation in every target repository.
- Keep decision-making deterministic. Agents, scripts and APIs execute actions through adapters, outside the core.
- Store execution state and audit history, not a duplicate work-item lifecycle.
- Require explicit execution authorization, bounded attempts, isolation and reliable recovery before enabling side effects.
- Prefer a single Python process and SQLite initially. Add infrastructure only when measured needs justify it.

## Documentation

- [Product overview](docs/overview.md): vision, scope and non-goals.
- [Operating guide](docs/operations.md): day-to-day work, local control and public observability.
- [Architecture](docs/architecture.md): boundaries, implementation status and roadmap.
- [Workflows](docs/workflows.md): reconciliation and a configurable software-delivery example.
- [Rule semantics](docs/rules.md): matching rules in YAML and JSON.
- [GitHub provider](docs/github-provider.md): discovery, draft publication and verified label writes.
- [Scheduling simulation](docs/scheduling-simulation.md): durable local rounds, limits, and recovery.
- [Dashboard](docs/dashboard.md): public read-only snapshots, visual design and publication.
- [GitHub-wide simulation](docs/simulation.md): current commands and report.
- [Development guide](docs/development.md): setup and extension boundaries.
- [Skills and execution boundaries](docs/skills.md): packaged worker instructions, operator authority and proposed skills.
- [Architecture decisions](docs/adr/README.md): design and trade-offs.
