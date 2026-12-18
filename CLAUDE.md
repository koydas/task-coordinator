# Task Coordinator — Claude instructions

Read `AGENTS.md` and `docs/architecture.md` before changing behavior.

The service discovers external work items, evaluates deterministic rules, schedules authorized operations, delegates execution to adapters, and records outcomes. External systems own business state; Task Coordinator owns execution state. Keep providers and actions behind interfaces; do not embed a development workflow or LLM implementation in the core.

The public dashboard uses read-only discovery and simulation. Explicit local sessions can run Claude Code and publish draft PRs. The operator can verify a local patch and approve a configured GitHub label. Read [ADR-0012](docs/adr/0012-operator-recovery.md) before changing recovery or authorization. Keep operator commands out of ticket execution. The [packaged worker skill](src/task_coordinator/skills/implement-ticket/SKILL.md) runs before untrusted issue data.

Keep `work --workflow` preview-only. See [ADR-0013](docs/adr/0013-workflow-forecast.md). A planned action carries no execution authority or proof of completion.

Read [ADR-0014](docs/adr/0014-local-workflow.md) before modifying local workflow execution. Only the operator can run `work-prepare` and `work-check`. A `workflow_checked` event grants no remote authority.

[ADR-0015](docs/adr/0015-workflow-drafts.md) reserves publication for explicit operator approval of draft-specific evidence. Keep workflow_drafts disabled by default. Only the operator runs work-observe. Observation cannot authorize further actions.

Keep private dashboard evidence separate from Pages. Follow [ADR-0016](docs/adr/0016-private-dashboard-evidence.md) for forecast precedence and opt-in patch previews. Never publish private URLs or rendered diffs.

[ADR-0018](docs/adr/0018-supervised-local-work-session.md) governs the supervised service. Keep `service` commands operator-only. The supervised session prepares local patches and never publishes, verifies or approves. A definition must never start itself at login or boot.
