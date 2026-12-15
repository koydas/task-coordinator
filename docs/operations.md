# Operating Task Coordinator

This guide separates the intended day-to-day experience from the capabilities actually available today. The aim is to coordinate work across repositories from one local control surface, without duplicating the backlog or installing a coordinator workflow in every repository.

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

Planned controls, introduced only as their service-side contracts become available:

| Control | Meaning and limits |
| --- | --- |
| Start / pause / resume | Explicitly enable or stop taking new work within trusted authorization. Pause is not cancellation of active attempts. A restart does not silently enable real execution. |
| Select or prioritize work | Schedule an already eligible, authorized operation or set an audited execution-order override; cannot bypass permissions, WIP or dependency/approval gates. |
| Approve a pending decision | Confirm the specific operation/artifact revision and policy gate; cannot widen trusted permissions or imply merge. |
| Cancel or stop | Request bounded cancellation where the adapter supports it; unknown outcomes must be reconciled, not reported as safely stopped. |
| Retry or rearm | Explicitly request a permitted new attempt or activation; enforce budget, current eligibility and effect reconciliation. An uncertain remote effect cannot be blindly repeated. |

A visible button is not an authorization mechanism. The coordinator revalidates current eligibility, target, policy, revision, capacity and execution identity at its service boundary. Unsupported controls are absent or clearly unavailable. Results, logs and private work remain local. No credentials are stored in browser-accessible data; loopback binding is the initial default, and control requests must have appropriate local authentication, origin/CSRF validation and audit. Remote access is a separate deployment decision.

## What can be used now (iteration 2)

After installing the package from an iteration-2-or-later checkout, the CLI is the operational interface for **simulation only**:

```bash
task-coordinator preview koydas --all --rules config/rules.example.json > preview.json
task-coordinator simulate --report preview.json --db coordinator-sim.sqlite > simulation.json
task-coordinator journal --db coordinator-sim.sqlite
```

The example rule matches an open issue with the `ai-ready` label and suggests `analyze`. Apply the label manually in GitHub only to tickets intended for the preview; the coordinator does not create or change labels. Repeat simulation with the same local database to see capacity constraints and durable deduplication. There is no agent dispatch or automatic provider mutation.

Render a local static copy of the result using the command in [dashboard guide](dashboard.md). That file is a report, not yet an interactive operations UI. The public Pages build performs its own read-only scan and independent, ephemeral simulation; it does not represent or control the local service or its journal.

## Delivery order

- **Iteration 2.1:** private local dashboard, initially read-only over the durable simulation journal and refreshable preview. Start with queue, match explanations, capacity, reservations, outcomes and drill-downs. No real action controls.
- **Iteration 3:** add a first isolated action adapter with explicit authorization, safe manual/paused defaults and verifiable result; expose only proven local start/pause or operation controls.
- **Iteration 4:** enable periodic reconciliation and authorized external transitions; expand local control with safe cancellation/retry and explicit approval gates as supported.
- **Iteration 5:** demonstrate the end-to-end configurable workflow over multiple repositories; measure human decisions, waiting time and actual outcomes.

Each vertical slice updates both relevant interfaces: the local surface for operation and the public surface for safe observable evidence. See [architecture](architecture.md), [ADR-0007](adr/0007-operational-control-surface.md) and [scheduling simulation](scheduling-simulation.md).
