# Development and testing

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
ruff check .
task-coordinator --version
task-coordinator issues koydas/task-coordinator
task-coordinator preview koydas --all --rules config/rules.example.json
```

## Documentation coverage

The iteration 4 CLI shipped six operator commands missing from the workflow diagrams and the worker handoff restrictions. The operating guide alone had the full list. Run `pytest -q tests/test_documentation.py` to check command coverage, ADR metadata and local Markdown links. Review diagram semantics and parse Mermaid separately when updating workflows. The simulation diagram describes only the preview path.

## Operator recovery checks

Run `pytest -q tests/test_work_recovery.py tests/test_work_review.py tests/test_local_dashboard.py` with loopback access. These tests use temporary journals, local Git fixtures and simulated provider responses. Check that legacy evidence survives rearm, stale inputs prevent dispatch, unconfirmed writes remain blocked, a matching remote observation releases the target without replay, and an unauthorized or late cancellation leaves the attempt intact. See [operator recovery](operations.md#operator-recovery).

## Issue 31 Bash regression

On [issue #31](https://github.com/koydas/repo-orchestrator/issues/31), Claude Code 2.1.345 denied two Bash calls before Python started. Reproduce on a synthetic workspace with the worker settings and a trivial `tests/test_docs.py`. Compare `"$TC_TEST_PYTHON" -I -B -m pytest -p no:cacheprovider tests/test_docs.py` with the same command using the literal `.tc-tmp/tests/bin/python`. Repeat with a word count, a Python stdin link check and pytest in one call. Both variable-based calls were denied under dontAsk. Both literal commands ran with identical permissions, including the compound command. Separate Bash calls now make failures easier to diagnose.

With the literal interpreter, collection on a copy of the original workspace exposed a missing `yaml` import. Refresh the coordinator with `python -m pip install -e '.[dev]'` to include PyYAML in the disposable worker environment. Run `pytest -q tests/test_work.py -k 'issue_31 or worker_python'`. The regression tests verify literal commands in the packaged prompt and successful imports from the disposable environment. A live diagnostic should use a copy without reserving a second attempt. Keep the original journal as historical evidence.

## Worker regression from repo-orchestrator #30

During [attempt 2](https://github.com/koydas/repo-orchestrator/issues/30), the worker found system Python without pytest. Claude then tried writing a temporary link checker and running it with uv. The compound command was denied in dontAsk mode. The trace does not isolate which part required permission. An in-memory fallback checked 32 links. The old adapter had no independent link evidence even when a quoted link was broken.

Reproduce offline with `pytest -q tests/test_work.py tests/test_work_review.py -k 'worker_python or ticket_prompt or preserves_scoped or markdown'`. Before the change the worker received no test interpreter, the prompt lacked in-memory guidance and the journal lacked independent check counts. Expect the disposable pytest suite to run, quoted broken links to be counted and publication to stop before commit. Verify the sandbox policy with `pytest -q tests/test_agent_backend.py`. The [operating guide](operations.md#worker-checks) covers installation, limitations and recovery.

## Regression test for denied Bash commands

During the macOS pilot on [repo-orchestrator #13](https://github.com/koydas/repo-orchestrator/issues/13), Claude finished a documentation change after a Bash permission denial. The adapter treated any entry in `permission_denials` as a failed run and stopped before validating the diff. The coordinator recorded `failed` and produced no patch.

On the second run, Claude reported success after a denied link check. The coordinator preserved the scoped patch with a warning. Independent documentation tests found a broken relative link in a quoted README excerpt. The link was relative to the original repository and resolved incorrectly in the new document. Compare new failures with the same tests on the unchanged base using the same dependencies.

The [pilot report](mac-pilot.md) records all three live outcomes and the separate target test results. The coordinator tests below use no live accounts.

Run the regression checks offline with synthetic events and a temporary Git repository.

```bash
pytest -q tests/test_agent_backend.py tests/test_work.py -k bash_denial
```

- The adapter requires a single successful result. Only Bash denials qualify for local review. Mixed denials, malformed records and incomplete runs fail.
- The patch must pass the existing scope checks. A Bash denial without a patch fails. With a patch, local mode records `prepared` and publication mode records `blocked`. Neither commits nor publishes.
- The journal test deliberately includes a broken link. It checks that the patch and warning survive reopening the journal, that raw command text stays in the private trace and that the scheduler does not retry the issue. The target repository's tests determine whether the document is valid.

See the [local work guide](operations.md) for manual review steps.

## Regression coverage for blocked publication

The [publication pilot](mac-pilot.md#blocked-publication-follow-up) exposed a gap after a successful run with Bash denials. The adapter retained the patch, but independent results could not authorize the original artifact. Recovery now records evidence against the existing attempt. Keep the default block and the public/private dashboard boundary intact.

Run `pytest -q tests/test_work_review.py tests/test_dashboard.py tests/test_work.py tests/test_agent_backend.py`. The offline fixtures use disposable Git repositories and synthetic Claude traces. The tests run a real pytest case on both snapshots and introduce a broken reference in the candidate. Remote operations are mocked. Confirm that stale evidence, missing tests, lost cases, denied scope, a moved branch, interrupted publication and a second approval cannot create another draft. Check the private alert independently of the public Pages renderer.

## Regression coverage for a moved default branch

Run `pytest -q tests/test_work_review.py -k "refresh or moved_base"`. The fixture reproduces the [stale approval incident](mac-pilot.md#incident--main-advanced-after-approval) with two local Git revisions. Before the fix, the dashboard reported only a generic block and the original evidence had no refresh path. The test now requires a specific alert, intact original index and patch, independent tests, a different validation ID, rejection of the old ID and a commit parented to the new base. Negative cases cover conflicts, rewritten history, lost test selection, revoked readiness, tampered artifacts, failed tests and another advance during review.

## Draft metadata regression

Reproduce the [#29 issue](mac-pilot.md#incident-involving-a-generic-title-and-missing-test-evidence) with `pytest -q tests/test_pull_request.py tests/test_work.py tests/test_work_review.py`. Before the fix, `test_approve_exact_tree_once_and_check_dashboard` received a generic title and no verified counts. The tests now inspect the arguments sent to the mocked GitHub CLI for direct, approved and refreshed publication. They also verify template precedence, checklist preservation, ambiguous selection, missing evidence, and the pinned base when the candidate edits a template.

## Repository layout

- `src/task_coordinator/core.py`: pure rule evaluation.
- `src/task_coordinator/github.py`: paginated read-only GitHub discovery.
- `src/task_coordinator/preview.py`: explainable rule simulation.
- `src/task_coordinator/cli.py`: discovery, preview, simulation, local work and journal inspection CLI.
- `src/task_coordinator/journal.py`: transactional simulated attempts and leases in SQLite.
- `src/task_coordinator/scheduler.py`, `scheduling_types.py`: provider-neutral candidate ordering, conflicts and limits.
- `src/task_coordinator/simulation.py`, `github_preview.py`: normalized preview-to-candidate adapter and no-op round orchestration.
- `config/rules.example.json`: preview rule schema example.
- `config/work.example.json`, `work_policy.py`: trusted work authorization and bounds.
- `work.py`, `work_journal.py`: bounded foreground dispatcher and separate real journal.
- `work_recovery.py`: explicit retries, remote observations and verified label requests.
- `work_review.py`: pinned comparisons and approval evidence for local checks and blocked drafts.
- `service.py`: operator-only install, start, stop and logs for a supervised local session (launchd, `systemd --user`); [ADR-0018](adr/0018-supervised-local-work-session.md).
- `local_dashboard.py`, `work_dashboard.py`: private HTTP view, optional queued cancellation and static snapshots.
- `worker_python.py`, `markdown_check.py`: disposable test environment and independent Git tree checks.
- `pull_request.py`: repository template selection, title conventions and draft evidence rendering.
- `work_adapter.py`, packaged implementation skill: isolated Claude Code execution (Claude or local Ollama), trusted Git patch gate and optional draft PR publishing.
- `src/task_coordinator/dashboard.py`: render a completed preview offline as static HTML.
- `src/task_coordinator/site_shell.py`: generated shared site-kit shell.
- `src/task_coordinator/dashboard_style.py`: dashboard-specific styles.
- `.github/workflows/dashboard.yml`: scheduled public read-only preview and Pages publishing.
- `tests/`: offline coverage for discovery, simulation, execution, recovery, dashboards and documentation.
- `.github/workflows/ci.yml`: pytest and Ruff on pushes and PRs.

## Extension boundaries

- Source adapters return normalized snapshots; they do not own rules.
- Rules return eligible action identities and explanations; they do not call APIs.
- Scheduler and journal implement local simulated reservations, bounded attempts and capacity. Real work never uses simulated lease expiry; its own journal blocks uncertain targets without automatic retry.
- The first Claude Code adapter executes explicit operations and reports structured outcomes and evidence; The model-provider selection lives in `agent_backend.py`; it has no authority to change the repository scope or publication policy. Additional adapters remain planned.
- External transitions must be authorized and applied through provider adapters.
- Keep software-specific workflows and agent details outside the core.

Before adding an external side effect, test the reservation, authorization, isolation, failure and reconciliation contracts. See [architecture](architecture.md) and [ADRs](adr/README.md).

Do not commit tokens, proprietary tickets or customer information.

## Current behavior and limits

See [simulation](simulation.md) and [GitHub provider](github-provider.md) for current discovery behavior. Preview reads the configured JSON or YAML rules; it never calls agents, modifies issues or persists execution state. The separate `simulate` command persists simulation-only attempts. See [scheduling simulation](scheduling-simulation.md). See [dashboard guide](dashboard.md) to render the preview offline. [Operating guide](operations.md) documents live work and its Mac prerequisites; tests use mocked providers/agent effects and real local Git, never live agents.

## Workflow planning checks

Run `pytest -q tests/test_workflow.py tests/test_documentation.py`. Synthetic GitHub responses and temporary journals exercise numeric ordering, cross-repository isolation, limits, interrupted scans, authorization and dashboard rendering. Confirm the YAML examples agree with the legacy JSON contracts. Parse Mermaid blocks with Mermaid and compare the forecast diagram to the CLI branches. These checks provide offline evidence only. The first macOS pilots predate workflow profiles.

## Local workflow candidate tests

Run `pytest -q tests/test_workflow_local.py tests/test_work_review.py tests/test_work_recovery.py`. The local cycle test uses a temporary Git repository, synthetic GitHub reads, a simulated worker and real pytest exports. Verify missing sections and unauthorized targets stop before reservation, changed inputs stop dispatch or verification, retries retain their binding, and interrupted work cannot silently restart. The [5.2 pilot](mac-pilot.md#iteration-52--issue-30-on-2026-12-16) exercised preparation and independent testing on one repository. A future authorized pilot needs a new private journal, explicit issue selection and human inspection before independent tests.

## Workflow publication tests

Run `pytest -q tests/test_workflow_local.py tests/test_work_review.py tests/test_work_recovery.py tests/test_documentation.py`. Use temporary repositories with simulated provider calls. Check opt-in, exact tree and parent, one-shot approval, stale evidence, advanced base, reconciliation after a lost confirmation and incomplete check runs. The 5.2 local pilot never published a PR. A real publication requires separate authorization.

### Late base move during workflow publication

Run `pytest -q tests/test_workflow_local.py -k late_base_move`. In `test_late_base_move_keeps_workflow_refreshable`, advance the remote tip after approval at the publisher's final pre-push check. Publication correctly stopped, but inspection of the retained candidate failed with “Missing previous validation”. The snapshot guard expected the legacy validated event. It now requires draft_checked for a prepared workflow candidate while preserving the legacy guard. Verify that the consumed approval cannot be replayed and refresh tests the new base and returns a new validation ID.

### README iteration drift

The README still advertised iteration 4 after the roadmap and operator commands advanced. The two status descriptions had no shared check. Run `pytest -q tests/test_documentation.py -k current_iteration` to compare the README banner with the latest experimental roadmap slice. The 5.3 banner distinguishes offline workflow publication tests from the earlier live pilots.

### Saved forecast after a targeted run

The 5.2 pilot showed #30 waiting in the saved batch forecast and independently checked in the journal. The renderer replayed all saved plans before the current attempts. Run `pytest -q tests/test_local_dashboard.py -k stale_forecast` to reproduce with a saved waiting issue followed by a targeted reservation. The issue must appear once in the journal view. Only unattempted issues remain in the collapsed forecast, with the original scan time and historical reasons.

### Session limit unit

The header rendered “1 tickets” for a saved scan with a one-ticket session limit. The unit was hard-coded in the plural. Run `pytest -q tests/test_local_dashboard.py -k session_limit` with limits of one and two tickets. The singular and plural units must match the saved count.

### Superseded approval and patch privacy

A queued generation left the earlier draft check counted as awaiting approval because each card was evaluated independently. Run `pytest -q tests/test_local_dashboard.py -k superseded`. Only the newest generation per issue may request action. Earlier generations remain visible as history. Run all of `tests/test_local_dashboard.py` with loopback access to check counters, forecast ordering, escaping, size limits, symlink rejection and hash mismatches. Run `pytest -q tests/test_local_dashboard.py -k global_progress` to check that the progress table lists only current workflow generations, ahead of the cards, with a dash for a missing draft step. In a browser, compare the default and opt-in views, check the table at 375 pixels, expand details and the forecast, and confirm the diff stays within its own scrolling area.

### Malformed evidence aborted the dashboard

With `--show-patches`, an older or malformed check event (no `binding`, a non-mapping `binding`, a non-string validation token) raised `KeyError`, `TypeError` or `AttributeError` outside the narrow file-error handler. The server answered 503 "Local data unavailable" for the whole page. Run `pytest -q tests/test_local_dashboard.py -k "malformed_evidence or refresh_token or refresh_evidence or symlinked_attempt"`. Before the fix `test_malformed_evidence_only_disables_patch_preview` (7 cases) and the non-string cases of `test_patch_preview_rejects_unsafe_refresh_token` failed with those exceptions. Now only the preview shows "Patch preview unavailable". The file is also opened with `O_NOFOLLOW`, closing the gap between the link check and the read.

### Unreadable GitHub aborted approval as drift

A network failure, timeout or unparseable response in the final live checks of a workflow approval appended `invalidated` and discarded a good `draft_checked`, although nothing had been pushed. Run `pytest -q tests/test_workflow_local.py -k "unreadable_github or real_drift"`. Before the fix all eight `test_unreadable_github_keeps_draft_check` cases failed because the check ended `invalidated` and the error was not the read-failure message. Now a failed read raises "Unable to read GitHub state", writes nothing and leaves the check approvable. `test_real_drift_still_invalidates_workflow_check` keeps the ADR-0015 behavior for a confirmed change.

### Worker venv lacked the Markdown parser

`check_tooling()` required `markdown-it-py` and `mdurl`, but `prepare_python()` did not copy them. In the disposable venv, `tests/test_documentation.py` (required by AGENTS.md) failed at collection with `ModuleNotFoundError: markdown_it`; the rest of this suite imported through `pythonpath = ["src"]`. Run `pytest -q tests/test_work.py -k worker_python_has_isolated`. Before the fix it failed importing `markdown_it` inside the worker interpreter. Both packages are now in the single `PACKAGES` list used by the check and the copy.

### Supervised session stop

A supervisor's SIGTERM could strand a running attempt as `unknown` and block its repository. Run `pytest -q tests/test_work.py -k stop_request` and `pytest -q tests/test_service.py`. `test_stop_request_drains_the_running_attempt_and_starts_no_other` sets the stop flag mid-attempt: the attempt must end `prepared`, a second issue must not start and the next session must find nothing `unknown`. `test_stop_request_interrupts_an_idle_poll_and_prevents_a_new_round` replaces the poll sleep with a 60 second wait: it failed, after a minute, in that mutation. The service tests cover the rendered launchd and systemd definitions, explicit start, refusal of a second instance and the absence of `--publish`, login activation or an `[Install]` section.

### Old GitHub CLI and check-run observation

`work-observe` uses `gh api --paginate --slurp`, which needs GitHub CLI 2.48. Older versions exit 1 without a usable message. Run `pytest -q tests/test_workflow_local.py -k "slurp or check_runs or read_pull or unconfirmed_draft"`. Before the fix `test_old_github_cli_reports_missing_slurp` failed with the generic "gh command failed (exit 1)". The check probes `gh api --help` for the flag after a failure instead of parsing versions. The remaining cases add failure coverage for pull request identity (base, head repository, number, branch, state), duplicate or mismatched check runs, and a non-draft, closed or merged PR at publication, which must leave the attempt `unknown`.
