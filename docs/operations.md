# Operating Task Coordinator

This guide separates the target day-to-day experience from the experimental local work mode and simulation available today. The aim is to coordinate work across repositories from one local control surface, without duplicating the backlog or installing a coordinator workflow in every repository.

## Intended daily workflow

Configure the service once: connected work-item sources, authorized execution targets, rule sets, action adapters, capacity and approval policy. Start locally on a workstation (for example, a MacBook); other deployment targets can follow. A newly configured instance is read-only/paused for real execution until intentionally enabled.

1. Create or refine a ticket in the appropriate existing GitHub repository. Continue using GitHub Issues as the authoritative backlog; no task has to be created a second time in the coordinator.
2. When the ticket is ready for agent work, assign the label or status configured by the rule (for example, `ai-ready`). This signals eligibility; it does not grant execution permission by itself. Leave manually handled work outside automatic eligibility.
3. The running coordinator observes the ticket, explains the matched rule, checks authorization and available global/per-target capacity, reserves an operation durably, and delegates to the configured adapter. If an approval is required before starting, the operation waits.
4. Open the local dashboard to see what is waiting, active, blocked or awaiting a decision across all authorized repositories. Inspect the reason, attempt history, and linked artifact/evidence; do not launch each agent manually.
5. Review the result against the agreed specification. For development work, the artifact may be a PR. Confirm acceptance on the actual reviewed revision and use the provider's merge/release controls. A separate verified transition may be proposed or applied only if explicitly configured, authorized and supported. A changed artifact needs fresh evidence.

If an issue or action is not eligible, it remains visible with an explanation rather than silently starting. The exact labels, workflow steps, approval gates and adapters are configuration, not built-in software-development stages. `ai-ready` is the current example configuration's label, not a universal mandatory convention. A future workflow may implement a different process, provider or non-code action.

## Three interfaces, distinct responsibilities

| Interface | Responsibility |
| --- | --- |
| GitHub Issues / other source provider | Authoritative backlog and business lifecycle, including requirement changes, source priority and acceptance/merge where applicable. |
| Private local dashboard | Operator control center: queue, current matches, capacity, active attempts, blocked work, outcomes, approvals and explicit operational commands supported by the service. |
| Public GitHub Pages | Read-only, deliberately public projection of preview/simulation/operational evidence; never a remote control surface. |

The private dashboard is not another ticket system. Changing a business status or priority must be done through the provider or a separately authorized provider transition. Local execution ordering or administrative overrides are explicitly distinguished from business-state changes and audited.

## Local control surface (target)

Use the same compact visual language as the public dashboard, but optimize for operational decisions. The local dashboard should show scan freshness, service mode, configured limits, capacity usage, eligible work and why it is waiting, a queue of active attempts, and a detail/history view linking evidence. Distinguish a blocked/deferred action, a simulation, real execution, unknown side-effect state, and human acceptance; never blend counts.

The table describes the target interface. Today the dashboard can optionally cancel a queued retry. Use the [operator CLI](#operator-recovery) for other implemented actions.

| Control | Meaning and limits |
| --- | --- |
| Start / pause / resume | Explicitly enable or stop taking new work within trusted authorization. Pause is not cancellation of active attempts. A restart does not silently enable real execution. |
| Select or prioritize work | Schedule an already eligible, authorized operation or set an audited execution-order override; cannot bypass permissions, WIP or dependency/approval gates. |
| Approve a pending decision | Confirm the specific operation/artifact revision and policy gate; cannot widen trusted permissions or imply merge. |
| Cancel or stop | Request bounded cancellation where the adapter supports it; unknown outcomes must be reconciled, not reported as safely stopped. |
| Retry or rearm | Explicitly request a permitted new attempt or activation; enforce budget, current eligibility and effect reconciliation. An uncertain remote effect cannot be blindly repeated. |

A visible button is not an authorization mechanism. The coordinator revalidates current eligibility, target, policy, revision, capacity and execution identity at its service boundary. Unsupported controls are absent or clearly unavailable. Results, logs and private work remain local. No credentials are stored in browser-accessible data; loopback binding is the initial default, and control requests must have appropriate local authentication, origin/CSRF validation and audit. Remote access is a separate deployment decision.

## Operator recovery

Use the same private `--state-dir` throughout. Supply the same trusted `--config` for policy-bound commands. Start with `task-coordinator work-status`. An attempt ID identifies one local execution, independently of the issue number. The examples use shell variables for IDs chosen by the operator. See [ADR-0012](adr/0012-operator-recovery.md).

### Confirm an uncertain outcome

Stop the worker and inspect the retained intent, journal and remote state. A session that ended without recording a result leaves the repository blocked. Acquiring the next exclusive work session marks stranded running attempts unknown. Choose exactly one expected observation.

```sh
task-coordinator work-reconcile --attempt "$ATTEMPT" --expect draft
```

- `draft` requires the original GitHub repository, head branch, recorded commit, base name and a single matching open draft.
- `absent` requires no remote issue branch and no matching PR in any state. This records an observation at that time. It never proves that a past effect was impossible.
- `label` requires the approved label on the original issue with the other checked inputs unchanged. A missing label cannot be cleared by checking for an absent branch.

Reconciliation performs reads only on GitHub. It never pushes, creates a PR or repeats a label request. A provider failure, different SHA, unexpected outcome or partial publication keeps the target blocked. Investigate in GitHub before trying another observation. Do not create a new journal to bypass an unknown outcome.

### Queue and cancel a local retry

Only the latest `prepared`, `failed`, `no_changes`, `cancelled` or `no_effect` attempt can be rearmed. The first rearm transaction upgrades older SQLite journals to keep multiple generations, preserving IDs, artifacts and review events. Stop older workers before upgrading. The limit is three attempts per issue including the original and cancelled entries.

```sh
task-coordinator work-rearm --attempt "$ATTEMPT"
task-coordinator work-status
```

Use the **new** attempt ID printed by rearm. Choose one action.

```sh
task-coordinator work-cancel --attempt "$QUEUED"
# Or explicitly launch one local worker
task-coordinator work-retry --attempt "$QUEUED" --execute
```

The normal polling worker never selects retries. The retry command accepts the same engine and model options. It cannot publish. The issue must still be eligible and match the saved input and policy. Cancel a stale queue entry before requesting another. Cancellation cannot stop a claimed attempt. Both the CLI and the [optional dashboard control](dashboard.md#local-operations) enforce that boundary.

### Verify a local patch and approve a label

This procedure applies only to legacy local attempts. For workflow candidates use [profile-bound checks](#prepare-and-check-one-workflow-issue).

Review the local patch first. Only use trusted repositories, patches and interpreters. The independent pytest runner executes code outside Claude's sandbox. Select existing test files on both revisions. A local check never authorizes a draft.

```sh
task-coordinator work-check --attempt "$ATTEMPT" --python "$TEST_PYTHON" --test tests/test_docs.py
```

To enable the optional GitHub action, configure `"verified_label": "patch-verified"` on the exact repository in the private policy **before checking**. Omission or null disables it. Use an existing label distinct from the readiness label, with 1–50 ASCII letters, digits, underscores or hyphens. Confirm its meaning and any GitHub automations it triggers. Review the latest check's test selection, counts, tree, patch and validation ID. Only after approving this specific change run the following command. It writes to GitHub.

```sh
task-coordinator work-transition --attempt "$ATTEMPT" --validation "$VALIDATION" --approve-label patch-verified
```

The adapter verifies the pinned patch, policy, issue digest, default branch, base SHA and label before adding only that label. Existing labels are preserved. The label records verification of a local patch, without accepting, merging or closing the issue. GitHub cannot atomically bind a label write to those inputs. The adapter records intent first and checks the returned issue by reading it again. If the result is uncertain, reconcile it. Never replay the write blindly.

## Worker checks

Install the worker extras in the coordinator environment before starting a session. Run `python -m pip install -e '.[work]'` or install `.[dev]` for development. No changes to work policy or sandbox settings are required.

Each attempt prepares a disposable venv in the workspace scratch directory before starting Claude Code. The worker receives `TC_TEST_PYTHON`, an absolute interpreter path. The coordinator copies PyYAML, markdown-it-py (with mdurl), pytest and its POSIX dependencies from the trusted installation without network access. From the workspace root, use the literal executable `.tc-tmp/tests/bin/python -I -B -m pytest -p no:cacheprovider` followed by the selected test paths. Use `.tc-tmp/tests/bin/python -I -B -` with standard input in a separate Bash call for in-memory checks. Claude Code 2.1.345 denied the variable-based executable in both checks on [issue #31](development.md#issue-31-bash-regression). Automatic pytest plugin loading is disabled. The scratch directory is removed before staging. The worker never installs packages from target manifests. Report missing dependencies and skipped commands. The agent can modify its own environment, so its results remain self-reported.

The coordinator independently parses added and modified UTF-8 `.md` and `.markdown` files in the staged Git tree. It checks relative Markdown links and images against tracked files and directories, including references and quotations. It checks Markdown fragments against generated heading IDs. It ignores external URLs, absolute paths, raw HTML and code examples. It does not scan unchanged documents for incoming links to deleted files. Custom anchors and unusual heading punctuation can require manual review. The parser reads at most 1 MiB per document and 16 MiB total.

Inspect `work-status` or the private dashboard. A broken link or incomplete check retains the local patch and stops publication before commit. A local-only attempt stays `prepared` with an alert. A publication request becomes `blocked`. Inspect the patch manually. The Bash-only recovery procedure cannot override a failed Markdown check. A clean Markdown result never clears a Bash denial. Validation and refresh check the candidate tree again. Approval requires matching evidence, so revalidate older pending Markdown approvals. Keep the independent review interpreter separate from the worker venv.

## Local CLI work mode (iteration 3, experimental)

### First session on macOS

Use Claude Code 2.1.345+ (required for the documented working-directory permission controls), GitHub CLI, Git and Python 3.11+. Authenticate `gh` and, for the default Claude engine, `claude` interactively first; configure your Git user name/email for publication. The default engine uses the normal Claude login, not an inherited API key or custom gateway. No tokens belong in the policy file. Only use your own trusted repositories and specifications; the native sandbox and path checks are not a hardened hostile-code isolation boundary.

```bash
cd ~/dev/task-coordinator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
gh auth status
claude auth status
cp config/work.example.json config/work.local.json
task-coordinator work
```

Edit the ignored `config/work.local.json` before running real work. The example lists exact repositories and path scopes, not permission to work on every repository. Configure a clear, nonempty issue specification and apply the readiness label on just one test ticket. Start with the read-only plan; then use:

```bash
task-coordinator work --execute --once
task-coordinator work-status
```

This batch produces local patch/log evidence only.

If Claude reports success after one or more permission denials limited to Bash, the coordinator still validates the patch against the authorized paths and size limits. It retains a valid, nonempty patch locally and records a warning in `work-status`. The state is `prepared` in local mode or `blocked` with `--publish`. Both paths stop before committing or publishing. Only a blocked draft can proceed through [independent validation and human approval](#recover-a-blocked-draft). Inspect `agent.log` to identify skipped commands and independently verify the work. A successful result alone cannot establish that the denied operation was unnecessary. Other denials, incomplete runs and Bash denials without a patch fail the attempt.

If a documentation check was skipped, run the target repository's link and anchor tests against both the patch and its base. Check relative links inside quoted Markdown too. Use the [base and candidate comparison](mac-pilot.md#repeat-the-comparison-without-calling-claude) to reproduce the independent checks without starting another agent. Verify the exact artifact even when there is no permission warning.

Inspect the prepared patch before enabling publication with a **different** ready ticket:

```bash
task-coordinator work --execute --publish --once
task-coordinator work --execute --publish
```

The last command keeps polling in the foreground until the session ticket budget is reached or you stop it (Ctrl-C). Each round dispatches at most `max_active` tickets, one per repository; rounds are separated by `poll_seconds`. Ctrl-C stops additional batches and waits for in-flight workers to finish or time out. A hard interruption leaves unknown persisted effects. A restart is never automatic. No background daemon, auto-merge, automatic issue-label mutations, automatic independent review, cost tracking or automatic retry is implemented.

### Draft titles and descriptions

Both `work --execute --publish` and `work-approve --publish` prepare the draft text before pushing. No extra model call is needed. The publisher reads the target's verified base, including the refreshed revision after a branch advance. An edit to a template in the candidate affects future publications once it lands on the default branch.

**Selection order**

1. Use a single `pull_request_template.md` or `.txt` in `.github/`, the repository root or `docs/`, in that order. Paths match without regard to case. See [GitHub's template locations](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository).
2. Otherwise, look for files in `PULL_REQUEST_TEMPLATE/` under those locations. Prefer the inferred change type (for example `docs.md`), then one file matching an issue label, then `default` or `pull_request_template`, then a sole remaining template. If the choice remains ambiguous, publication stops before push.
3. Fill missing title or body conventions from `.github/CONTRIBUTING.md`, `CONTRIBUTING.md`, `docs/CONTRIBUTING.md`, `AGENTS.md` and `CLAUDE.md` in order. Use a line such as `PR title: [#<issue-number>] <subject>` or a pattern under a **PR title** heading. For a body, put a fenced Markdown example under **PR description template**, **PR body** or **Pull request template**.
4. Generate any missing fields. Keep a conventional issue title when possible. Otherwise infer the type from the changed files, issue labels and subject. A milestone like `M4 design:` supplies scope `m4`. The default title includes the issue number. The body lists actual additions, updates and removals, the issue reference and the test evidence.

**Example template** in the target repository's `.github/pull_request_template.md`

```markdown
<!-- PR title: {{type}}({{scope}}): {{subject}} (#{{issue_number}}) -->
## Goal
{{summary}}

## Changes
{{changes}}

## Validation
{{tests}}

## Reviewer checklist
- [ ] Confirm acceptance criteria
- [ ] Check CI
```

The optional title directive and a single-line `title:` in a leading front matter block are coordinator conventions. Use `{{issue_title}}` for the full issue title or `{{subject}}` for its subject. The renderer also recognizes conventional title fields such as `<type>(<scope>): <subject>`. Without explicit body tokens it fills common Markdown headings such as Goal, Summary, Changes, Testing, Validation and their supported French equivalents. Missing sections are appended. Checklist items remain for people to verify.

**Evidence and limits.** A validated draft includes the selected pytest totals on both revisions and short commit IDs. A direct draft explicitly states that independent results are unavailable. A passing local suite never certifies GitHub CI. Only target repository files are read. Inherited account defaults, arbitrary prose and GitHub rulesets are outside this parser. Selected metadata must be regular UTF-8 files up to 60,000 bytes. Check competing names, symlinks, encoding and size if metadata preparation blocks a draft. Do not clear the journal to retry.

### Recover a blocked draft

For a moved default branch, follow [the refresh procedure](#refresh-after-the-default-branch-moves). Use this initial validation only when a previous `work --execute --publish` attempt was blocked by Bash denials after a successful agent result. Do not start another session with a fresh journal. For a local-only `prepared` patch, use [work-check](#verify-a-local-patch-and-approve-a-label). A changed ticket, an unrelated block and an uncertain publication are ineligible for draft validation. Normal publication without denials is unchanged.

**1. Inspect the original attempt.** Use the same private state directory and policy throughout. This example uses the dedicated #13 publication journal. For a default installation use `$HOME/.local/state/task-coordinator/work`. Check the issue, attempt number, denied commands, current permissions and retained diff before running tests.

```bash
state="$HOME/.local/state/task-coordinator/publish-13"
task-coordinator work-status --state-dir "$state"
task-coordinator work-dashboard --state-dir "$state"
```

**2. Validate independently.** Set `TEST_PYTHON` to the absolute path of a trusted Python interpreter with pytest and the target's dependencies installed. Use an environment appropriate for the target. The pilot used Python 3.13 and repo-orchestrator's dev and investigation extras. Choose meaningful existing test files yourself. The ticket and the worker cannot select the checks. Use explicit `--config` on both validation and approval if the original policy is outside `config/work.local.json`.

```bash
task-coordinator work-validate --state-dir "$state" --attempt 1 \
  --python "${TEST_PYTHON:?Select a trusted test environment}" \
  --test tests/test_docs.py --test tests/test_docs_m2.py --test tests/test_docs_m3.py
task-coordinator work-status --state-dir "$state"
task-coordinator work-dashboard --state-dir "$state"
```

Validation runs repository code as the local user. Review test files, plugins and the candidate first. Fresh directories, a temporary home and a reduced environment limit accidental interference. They do not restrict host filesystem or network access. No packages are installed. No GitHub write or agent dispatch occurs in the validator itself.

The same pytest files must exist on both trees. Each suite has the policy timeout. Errors, skipped cases, empty results, missing baseline cases and timeouts block approval. Private output is under `attempt-1/validation-<id>/baseline.log` and `candidate.log` when the respective check ran. Inspect the latest review in `work-status`. Compare its patch SHA-256 with the reviewed artifact and check whether the selected tests cover the blocked operations. Revalidate after any change. A new validation supersedes the previous one.

**3. Human decision.** A green result leaves the attempt `blocked`. Stop here unless the operator explicitly authorizes a draft for this exact patch. Only then set `VALIDATION_ID` to the returned identifier and run the following command. It can commit, push and open a GitHub draft.

```bash
task-coordinator work-approve --state-dir "$state" --attempt 1 \
  --validation "${VALIDATION_ID:?Review and select the latest successful validation}" --publish
```

The command requires Git identity and GitHub access. It does not start Claude. It checks the default branch, ticket, readiness and base before pushing. It never replaces an existing remote branch or merges. A changed patch, evidence or policy requires fresh review. If publication is uncertain, inspect the branch and PR in GitHub and the journal before any further action. Do not retry or clear the journal. Refresh the private snapshot after each operation. See [ADR-0009](adr/0009-independent-patch-validation.md).

### Refresh after the default branch moves

**When to use it.** If publication stopped with `Default branch moved; patch retained`, inspect the original journal and the incoming changes. Confirm the target is still trusted. Use the original state directory, attempt number and policy. A changed issue, renamed default branch or unknown push requires investigation. Do not clear the journal or restart Claude.

**Reapply and test.** For the [#13 incident](mac-pilot.md#incident--main-advanced-after-approval), the operator used the following procedure with the existing trusted Python 3.13 environment. Adapt the paths and tests for other targets. Keep all previously validated test files. For a directly blocked publish with no earlier validation, choose the relevant files yourself.

```bash
state="$HOME/.local/state/task-coordinator/publish-13"
task-coordinator work-refresh --state-dir "$state" --attempt 1 \
  --python "${TEST_PYTHON:?Select the trusted test environment}" \
  --test tests/test_docs.py --test tests/test_docs_m2.py --test tests/test_docs_m3.py
task-coordinator work-status --state-dir "$state"
task-coordinator work-dashboard --state-dir "$state"
```

The coordinator fetches the new tip and checks ancestry from the original base. A temporary index keeps the first diff and checkout intact. New checks use the same [trust and environment requirements](#recover-a-blocked-draft) as validation. The command neither calls Claude nor publishes.

**Review the new artifact.** Read the latest successful review's `evidence.artifact` at `attempt-1/validation-<new-id>/changes.patch`. The attempt's top-level artifact still references the original patch while blocked. Compare `original.base_sha`, `binding.base_sha`, the new tree, test counts and private logs. Only the latest validated ID can be used in the [separate human approval step](#recover-a-blocked-draft). An unchanged diff still requires fresh approval.

| Failure step | Operator response |
| --- | --- |
| Scope or integrity | Check the trusted intent, original and candidate diffs, journal, policy and test selection. Do not edit evidence. |
| Live inputs or fetch | Check access, issue, readiness and branch identity. |
| Reapply | Check for a conflict, already applied change or rewritten history. Stop for human review. |
| Baseline or candidate | Inspect the corresponding private log and address the failure before revalidating. |
| Live recheck | Inspect intervening changes before requesting another refresh. |

### Choose the model provider

The same Claude Code agent harness supports the existing Claude login or an
explicitly selected Ollama model. Both use the same skill, isolation settings,
scope checks, journal and trusted draft publisher.

| Option | Meaning |
| --- | --- |
| `--engine claude` | Default. Uses the existing Claude login; `--model sonnet` or another available Claude model is optional. |
| `--engine ollama --model <local-tag>` | Calls the local Ollama Anthropic-compatible endpoint at `127.0.0.1:11434`. Requires an installed model with tool calling, no Claude cloud login, no automatic pull. |

For local work, start Ollama on your Mac and run `ollama list`. Choose the exact
installed Qwen tag; the example below is illustrative, not a requirement or
automatic download:

```bash
ollama list
task-coordinator work --execute --once --engine ollama --model qwen3-coder:30b
task-coordinator work --execute --publish --engine ollama --model qwen3-coder:30b
```

Ollama caps parallel work at **one** concurrent agent to limit local memory use.
Claude uses configured capacity. The worker rejects missing, cloud-tagged and
non-tool-capable models before execution, checks local availability again before
dispatch, passes only the loopback model endpoint and exact tag, and does not
fall back to Claude or Codex. To guarantee Ollama itself cannot delegate inference
to its cloud, disable its cloud features in your existing `~/.ollama/server.json`
with `"disable_ollama_cloud": true` or launch the server with
`OLLAMA_NO_CLOUD=1`, then restart Ollama. See the
[Ollama local FAQ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
and [Claude Code integration](https://docs.ollama.com/integrations/claude-code).
Do not overwrite other server settings. The worker does not change Ollama's
configuration. Select a model with suitable context length and tool competence;
local compatibility and performance must be tested on the actual Mac.

The operator selects the engine per session; no automatic model routing or retry
on another engine. The same journal deduplicates tickets across both engines.
A locally prepared or failed issue is not reattempted automatically after an
engine change. Requested engine and model appear in each attempt's `intent.json`.

### Local policy and safety

| Field | Constraint |
| --- | --- |
| `repositories` | Nonempty exact GitHub repository names (case-insensitive), each with explicit `allowed_paths` |
| `allowed_paths` | Exact file or relative directory prefix ending in slash; protected files always denied |
| `ready_label` | Exact, case-sensitive label; a nonempty ticket body is required before dispatch |
| `max_active` | 1–4 total with Claude, capped at 1 with Ollama, always 1 per repository |
| `max_tickets` | 1–20 attempts per session, including blocked/failed attempts |
| `poll_seconds` | 10–3600 seconds |
| `timeout_seconds` | 60–3600 seconds per agent invocation; Git/gh have separate bounded command timeouts |

The worker uses an isolated temporary-style checkout per attempt, with a separate untrusted working copy (no Git metadata) and trusted Git index for patch validation. It invokes Claude Code non-interactively in safe mode with explicit settings, no project/user setting sources, disabled hooks/MCP/Chrome, restricted file tools, dontAsk permissions, mandatory Bash sandbox with strict network allowlist and no unsandboxed commands, and no GitHub tokens in the agent environment. Runs are bounded to 40 agent turns plus the configured timeout; a failed/denied or incomplete run is not published. It never falls back to full access. Managed Claude settings can override local policy; verify the effective restrictions with a controlled Mac pilot. See [Claude Code permissions](https://code.claude.com/docs/en/permissions) and [sandbox settings](https://code.claude.com/docs/en/settings-reference). The packaged [implementation skill](../src/task_coordinator/skills/implement-ticket/SKILL.md) instructs appropriate tests; the agent's log is evidence of reported checks, **not** independent verification. The trusted publisher rechecks the live specification and readiness, the repository's current default branch name (a switch blocks with `Default branch changed; patch retained` and requires investigation) and pinned base, permits only scoped files (including new/deleted files), rejects links/submodules and protected paths, and creates an absent dedicated branch and a draft PR without merge. No claim of protection against all malicious code or secret reads: use trusted targets, inspect logs privately, and validate the actual Mac sandbox before unattended execution. Dependency installation requiring network or edits to CI, manifests, rules, skills, ADRs, hidden files or configuration requires a separate human operation.

The private state directory defaults to `~/.local/state/task-coordinator/work` (mode 0700). It contains the real `work.sqlite` journal, per-attempt `intent.json`, workspaces, `agent.log` and any `changes.patch`. Keep it private; never publish it. Use one state directory on a single workstation. `work-status` is read-only local visibility while a session runs. `prepared` and `draft_pr` describe artifacts, not accepted work. Discovery can start only the first attempt per issue. Failures, local prepared patches and closed/reopened issues are not automatically rearmed. Interrupted or uncertain publication blocks that repository until manually reconciled. Do not clear the database just to retry; inspect the branch/PR and journal first. See [operator recovery](#operator-recovery) for explicit retries. Config changes take effect on the next explicitly started session.

### Simulation remains separate

```bash
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
task-coordinator simulate --report preview.json --db coordinator-sim.sqlite > simulation.json
task-coordinator journal --db coordinator-sim.sqlite
```

Simulation never invokes an agent or mutates GitHub. It uses a different database and preview policy. The public Pages build runs this independent read-only simulation, not the private work loop.

## Delivery order

- **Iteration 3 (first local work mode):** CLI preview, bounded explicitly enabled dispatch with Claude Code (Claude or Ollama), durable real-attempt journal and optional draft-only publishing. The [macOS pilot](mac-pilot.md) covered local Claude patch preparation and independent documentation tests. Validate your own environment before live publication.
- **Iteration 3.1:** Run `task-coordinator work-dashboard --serve` for [local operations](dashboard.md#local-operations). Refresh reads real attempts, the optional saved queue preview and an optional simulation journal. The optional cancellation control is limited to queued retries.
- **Iteration 3.2:** [Worker checks](#worker-checks) provide disposable pytest tooling and independent Markdown validation.
- **Iteration 4:** [Operator recovery](#operator-recovery), local checks, explicit label approval and cancellation of queued retries.
- **Iterations 5.1–5.3:** Forecast profiles, prepare and verify local candidates and optionally approve a workflow draft and observe its checks.
- **Iteration 5.3.1:** [Journal-first private dashboard](dashboard.md#journal-first-review) with optional verified patch previews.
- **Iteration 5 target:** demonstrate configurable end-to-end multi-repository workflows beyond the first implementation action.

Each slice preserves public/private separation. See [architecture](architecture.md), [ADR-0007](adr/0007-operational-control-surface.md), [ADR-0008](adr/0008-local-work-mode.md) and [scheduling simulation](scheduling-simulation.md).

## Run tickets on this repository

[work.self.example.yaml](../config/work.self.example.yaml) and [workflow.self.example.yaml](../config/workflow.self.example.yaml) authorize only `koydas/task-coordinator`, one worker, one ticket and a profile that stops at `verify`. Copy them to `config/work.local.yaml` and `config/workflow.local.yaml`, then follow [prepare and check one workflow issue](#prepare-and-check-one-workflow-issue). Create the `ai-ready` label first; the repository does not have it. Run on the macOS workstation: the worker sandbox is required (`failIfUnavailable`) and absent from the cloud container. Keep `workflow_drafts` false and use a fresh private state directory.

The protected-path gate stops the worker from editing `AGENTS.md`, `CLAUDE.md`, `pyproject.toml`, `config/`, `docs/adr/`, `.github/` and any `skills/` directory. [AGENTS.md](../AGENTS.md) requires ADR, CLAUDE.md and SKILL.md sync for behavior changes, so choose tickets whose documentation sync stays within `docs/` outside the ADRs, or complete the sync by hand after `work-prepare` and before `work-check`. The first live runs on this repository are the evidence for this limit; record them in the [pilot report](mac-pilot.md).

## Run as a supervised service

[ADR-0018](adr/0018-supervised-local-work-session.md) governs this mode. Install Claude Code (2.1.345 or newer) and the GitHub CLI on the host and authenticate both as for [local work](#first-session-on-macos), keep Git available, and create a private policy as in the [first session](#first-session-on-macos). Run the commands below from the virtual environment that has `task-coordinator` installed. Use one private state directory throughout.

```sh
task-coordinator service install --config config/work.local.yaml --state-dir "$STATE"
task-coordinator service start --state-dir "$STATE"
task-coordinator service status --state-dir "$STATE"
task-coordinator service logs --follow --state-dir "$STATE"
task-coordinator service stop --state-dir "$STATE"
task-coordinator service uninstall --state-dir "$STATE"
```

`install` validates the policy and the engine, finds `claude`, `gh` and `git` on the current `PATH`, and writes a definition. It does not start anything. `start` is a separate, explicit action. The service then runs `task-coordinator work --execute` with that policy: it polls the authorized repositories, takes issues with the readiness label one at a time per repository and prepares **local patches only**. It never publishes (`--publish` is not in the definition), and it does not verify, approve or label: those stay with the operator through [`work-check` and the commands above](#verify-a-local-patch-and-approve-a-label).

- **Authorization.** The policy file and the readiness label authorize the work, as for any session. The definition is installed outside `~/Library/LaunchAgents` on macOS and has no `[Install]` section on Linux, so a login or reboot never starts it. A reboot ends the service; run `start` again.
- **Budget.** A session ends after the policy's `max_tickets` attempts and is not restarted. Run `start` again for a new budget. The service restarts only after a failure, such as an expired login, and waits five minutes between tries.
- **Stopping.** `stop` sends SIGTERM. The coordinator finishes and records the running attempt, starts no other and exits. The supervisor waits the policy's `timeout_seconds` plus five minutes before killing it. A kill, crash or power loss mid-attempt leaves it `unknown` at the next session and blocks that repository until [`work-reconcile`](#confirm-an-uncertain-outcome).
- **macOS.** The service is a launchd job in your `gui` domain, so it needs your logged-in session to read the Claude and `gh` credentials from the Keychain. Logs are in `service.log` in the state directory.
- **Linux.** The service is a `systemd --user` unit in `~/.config/systemd/user`. Logs are in the journal (`service logs`). It ends at logout unless you enable lingering for your user yourself.
- **Windows** is not supported: real work sessions already need a POSIX host.

The supervised session uses the legacy `work` path: it checks only that the issue has a non-empty body, not the [required sections](rules.md#specification-requirements) that `work-prepare` enforces. Both share one journal and never attempt the same issue twice. Definitions were rendered and the commands exercised offline with simulated `launchctl` and `systemctl`. A first live start on each platform is still the evidence for the real supervisor behavior.

## Forecast a workflow

Install the work extra and authenticate the GitHub CLI as for local preview. Copy [work.example.yaml](../config/work.example.yaml) and [workflow.example.yaml](../config/workflow.example.yaml) to the ignored local paths below. Review the exact targets, scopes, limits and profile bindings before scanning. Use a fresh private state directory for experiments.

```sh
state="$HOME/.local/state/task-coordinator/forecast"
task-coordinator work --config config/work.local.yaml --workflow config/workflow.local.yaml --state-dir "$state" --save-preview
task-coordinator work-dashboard --state-dir "$state" --serve
```

The CLI prints JSON with mode `workflow-preview` and a plan per open issue. Each plan has an issue ID, profile, ordered actions, nullable next action and reason. Remove `--save-preview` to leave the previous scan unchanged. The command can initialize a private journal but reserves no attempts. An incomplete scan leaves the prior snapshot intact. Invalid profiles and combinations with `--execute` or `--publish` fail before authentication.

A forecast never constrains a separate legacy execution. Omitting `--workflow` restores the existing work behavior, including direct implementation when explicitly enabled. Keep supplying the YAML policy via `--config` on policy-bound commands. The default remains `config/work.local.json`.

## Prepare and check one workflow issue

Use a trusted private policy and profile as in [forecast setup](#forecast-a-workflow). Keep the same private state directory throughout the lifecycle. Separate journals do not share deduplication or locks. Authenticate GitHub CLI and configure the same Claude Code tooling as for local work. Only run the command below after authorizing the specific issue and agent session. Set ISSUE to a quoted canonical reference such as 'owner/project#7'.

```sh
policy=config/work.local.yaml
profile=config/workflow.local.yaml
task-coordinator work-prepare --config "$policy" --workflow "$profile" --state-dir "$state" --issue "$ISSUE" --execute
task-coordinator work-status --state-dir "$state"
```

This runs at most one local attempt. It accepts the existing engine and model options. There is no polling, automatic retry or publication flag. An invalid specification stops before reservation. Fix it on GitHub before trying again. The worker rechecks the issue digest before dispatch. A changed issue after reservation can leave a failed generation. A prepared patch still needs review.

Inspect the retained changes.patch and the trace. Only proceed for trusted repositories, a reviewed diff, known test files and a trusted Python environment. Pytest executes code outside the worker sandbox. Set ATTEMPT to the printed ID and TEST_PYTHON to an absolute interpreter path. Replace the sample test with a path present on both revisions. Repeat --test for additional files.

```sh
task-coordinator work-check --config "$policy" --workflow "$profile" --state-dir "$state" --attempt "$ATTEMPT" --python "$TEST_PYTHON" --test tests/test_docs.py
```

By default a successful check appends `workflow_checked` with a validation ID, configuration and input digests, Git binding and test counts. The attempt stays prepared. This ID cannot authorize a label or draft. The legacy label procedure applies only to non-workflow local attempts.

For an interrupted check, inspect the journal and rerun the check explicitly after resolving the cause. For an interrupted worker, follow [uncertain outcome recovery](#confirm-an-uncertain-outcome). Never repeat an uncertain effect. An advanced base can use [workflow refresh](#approve-and-observe-a-workflow-draft). A changed issue requires fresh preparation. Use the [existing retry procedure](#queue-and-cancel-a-local-retry) for rearmable states and add the same `--workflow "$profile"` option to both `work-rearm` and `work-retry`. Rearm checks the current specification against the supplied policy and profile. Claim checks the queued binding again. A mismatch leaves the queue entry available for cancellation. The three-generation limit includes cancelled entries.

## Approve and observe a workflow draft

**Before preparation**, set `workflow_drafts: true` on the exact trusted repository and include `publish-draft` after `verify` in its profile. Use the [single-issue preparation procedure](#prepare-and-check-one-workflow-issue) with those files. Ensure GitHub authentication, repository write permission and a global Git author name and email are available. No remote write happens during preparation or testing.

A passing check under both permissions records `draft_checked` and returns a validation ID. A previous local-only check cannot be promoted by editing configuration. Recheck the retained diff, independent counts, denials, base and tree in work-status. The operator must explicitly approve that exact candidate. Set VALIDATION_ID from the latest successful result. The following command creates a commit, pushes a new branch and opens a draft PR.

```sh
task-coordinator work-approve --config "$policy" --workflow "$profile" --state-dir "$state" --attempt "$ATTEMPT" --validation "$VALIDATION_ID" --publish
```

A changed issue or policy stops publication. Inspect any existing branch or PR before proceeding. If GitHub cannot be read at the final pre-push checks (network failure, timeout, unparseable response), approval stops with "Unable to read GitHub state" before any remote write. That is not drift, so the check stays valid and the same approval can be retried. A confirmed change (issue, base, existing branch or PR) still invalidates the check. A known stop before push leaves the patch prepared. After invalidation or a consumed approval, obtain a fresh check. An advanced base requires the following separate refresh with all previous test files. This also works when the base moved before the first check.

```sh
task-coordinator work-refresh --config "$policy" --workflow "$profile" --state-dir "$state" --attempt "$ATTEMPT" --python "$TEST_PYTHON" --test tests/test_docs.py
```

Inspect the new validation directory's changes.patch, parent, tree and test evidence before any new approval. Refresh cannot publish. A conflict, rewritten history or another base change stops the check. For uncertain publication follow [operator recovery](#confirm-an-uncertain-outcome). A branch without a matching PR remains blocked. Never repeat the push or PR request on an uncertain result.

Once publication or reconciliation confirms a workflow draft, read its current state and check runs on demand:

```sh
task-coordinator work-observe --config "$policy" --state-dir "$state" --attempt "$ATTEMPT"
```

This command needs GitHub CLI 2.48 or newer (`gh api --slurp`) and fails with a clear message otherwise. It reads GitHub and appends a private observation. A failed read leaves the last successful observation historical. Re-run observation to refresh it. A different head needs its own review. The command cannot approve, update, mark ready or merge a PR.

## Inspect private results

Run `.venv/bin/task-coordinator work-dashboard --state-dir "$state" --serve` from the checkout. Use the same private state directory as the worker. Review the workflow progress table, current alerts, issue budgets and attempt details before consulting the collapsed historical forecast. Add `--show-patches` only when everyone with access to the local session may read the [embedded verified diffs](dashboard.md#optional-patch-preview). This flag requires `--serve` and does not enable cancellation. Restart the dashboard after updating the installed code. Refresh only rereads local evidence.
