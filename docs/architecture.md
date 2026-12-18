# Architecture

Task Coordinator is a lightweight service for deterministic coordination of external work. It is not a coding agent or a development pipeline.

## Ownership boundaries

| Component | Responsibility |
| --- | --- |
| Source adapters | Normalize external snapshots and apply explicitly authorized provider transitions. |
| Rule engine | Pure, explainable selection of eligible actions; no I/O or LLM calls. |
| Scheduler | Prioritize eligible work, enforce global/per-target concurrency and reserve execution capacity. |
| Executor | Delegate a reserved operation to a configured action adapter and capture its result. |
| Execution journal | Durable intent, attempts, leases, outcomes and audit references; not the external business lifecycle. |
| Action adapters | Execute specific operations through agents, scripts, CI or APIs; report structured outcomes and evidence references. |

External systems such as GitHub or Azure DevOps remain authoritative for work-item status, tags, and business decisions. Neither the coordinator nor an agent may silently widen its own authorization.

```mermaid
flowchart TD
    GH[GitHub issues, PRs and checks] -->|Read| Scan[Discovery and rule matching]
    Scan --> Preview[Public preview and simulation]
    Preview --> Pages[Read-only Pages]
    Scan -->|Bound targets only| Forecast[Private workflow forecast]
    Journal -->|Read history| Forecast
    Forecast -->|Optional saved scan| UI
    Scan -->|Authorized work session| Worker[Foreground worker]
    GH -->|Exact issue read| Spec[Explicit work-prepare and structural check]
    Spec -->|Reserve with evidence| Journal
    Spec -->|Local only| Worker
    Worker --> Agent[Claude Code in restricted workspace]
    Agent --> Gate[Trusted scope and Markdown checks]
    Gate -->|Local result| Journal[(Private SQLite journal)]
    Supervisor[launchd or systemd user unit] -->|Explicit service start, SIGTERM drains| Worker
    Gate -->|Publication enabled and checks passed| Draft[Draft publisher]
    Journal --> Check[Independent base and patch tests]
    Check -->|Blocked draft approval| Draft
    Check -->|Workflow evidence| Journal
    Check -->|Workflow draft opt-in and exact human approval| Draft
    GH -->|work-observe on confirmed workflow PR| Journal
    Check -->|Legacy local check and explicit label approval| Label[Verified label adapter]
    Draft -->|Recheck and publish| GH
    Label -->|Recheck and add label| GH
    Draft --> Journal
    Label --> Journal
    Journal --> UI[Private dashboard]
    Journal -->|Current checks only| Patch[Optional verified diff preview]
    Patch -->|Loopback only| UI
    UI -->|Opt-in cancellation of queued retry| Journal
    Journal --> Operator[Operator CLI]
    Operator -->|Reconcile against GitHub| Journal
    Operator -->|Claim an explicitly queued retry| Worker
```

The diagram shows the implemented GitHub paths. The public build uses a separate simulation database. The private CLI and optional dashboard control share the real journal. [Operator workflows](workflows.md#operator-recovery) detail the decisions at each boundary. Other providers and general adapter registration remain future work.

## Operating model

Use a polling-based reconciliation loop initially; it observes external state, plans eligible actions, reserves work durably, delegates, records results, and observes again. No LLM participates in control-plane decisions. A central configuration declares providers, allowed execution targets, rules, action adapters and capacity; discovery alone never authorizes execution.

Execution and provider transitions are separate side effects. Re-read eligibility and authorization before dispatch and before external mutation. Persist effect intent before invoking an adapter, and reconcile uncertain outcomes rather than blindly retrying. Never claim exactly-once external effects without an adapter-specific idempotency or reconciliation contract.

For repository work, isolate each attempt's workspace, scope credentials to authorized targets and operations, and pin evidence to the relevant artifact/revision. A successful agent exit is not evidence of a valid result. Independent review and human acceptance can be required by configured policy.

## Operational surfaces

GitHub Issues (or another provider) is the authoritative backlog. The [private snapshot](dashboard.md#private-work-snapshot) presents real outcomes and validation history. The [local dashboard](dashboard.md#local-operations) shows saved matches, estimated queue capacity and journal evidence. It will become the user's control center for supported, explicitly authorized operations; it never becomes a second work-item system. Use loopback initially, local authentication and origin/CSRF protection for mutating requests, and the same trusted service boundaries for CLI and UI. Default real execution to paused until explicitly enabled.

An optional [supervised service](adr/0018-supervised-local-work-session.md) runs the same foreground session under launchd or `systemd --user`. It prepares local patches only, never starts itself at login or boot, and stops by draining the running attempt.

GitHub Pages is a static public reporting projection that cannot reach or control the local service. Do not publish private tickets, tokens, local attempts or unredacted logs. The private dashboard and CLI share local journal data.

See [operations](operations.md) and [ADR-0007](adr/0007-operational-control-surface.md).

## Initial deployment

A single Python service/process with SQLite and pluggable adapters. No message broker, distributed scheduler, LangGraph or microservices in the initial architecture. SQLite is the coordinator's execution store, not a replica of GitHub or Azure DevOps. Add distributed infrastructure only when single-instance capacity or availability is demonstrably insufficient.

## Iterative delivery roadmap

Every iteration is a usable vertical slice: runtime behavior (or simulation), offline tests, documentation, local operational visibility and a safe read-only public projection where relevant. Avoid implementing infrastructure in isolation or waiting until the full development workflow exists to expose outcomes. Prefer one small PR per increment with a demonstrable exit criterion. The first dashboard uses GitHub Pages as a static reporting surface; the coordinator remains independently deployable.

| Iteration | Usable capability and exit criterion | Local dashboard evolution | Public Pages evolution |
| --- | --- | --- | --- |
| 0 — Discovery foundation (implemented) | Paginated read-only GitHub discovery, deterministic status/tag rules and explainable suggestions. No external writes. | CLI JSON preview. | Not available. |
| 1 — Public visibility (implemented and deployed) | Generate and publish a static view of a complete, public-only read-only preview; show freshness, matching/unmatched issues, suggested actions and reasons. | Static local render only. | GitHub Pages overview; never imply an action ran. |
| 2 — Durable simulated scheduling (implemented) | Persist intent and attempts, enforce deduplication and global/per-target WIP, recover simulated reservations across restart. No real action effects. | Durable journal history via CLI. | Current-round capacity, simulated completions and skipped reasons. |
| 3 — Local work mode (experimental) | Explicitly enabled bounded CLI session; Claude Code (Claude or local Ollama), scoped patches and optional draft PRs, separate real journal, no automatic retries. [Mac pilot](mac-pilot.md) completed through human-approved draft publication. [Draft metadata](adr/0011-repository-pr-metadata.md) is generated in the GitHub adapter. | CLI preview, status and local artifacts. | Public independent simulation only. |
| 3.1 — Local control surface (read-only, implemented) | Private loopback read-only view over preview and real/simulated journals; explain waiting, blocked and attempted work. | First local operations dashboard; refresh and drill-downs. | No private journal publication. |
| 3.2 — Worker checks | Per-attempt pytest environment and independent staged Markdown checks before publication. Existing sandbox and approval gates remain in force. | Private counts and incomplete checks alongside Bash warnings. | No worker evidence published. |
| 4 — Reconcile and transition (experimental) | Reconcile observed drafts, absence and label effects. Queue bounded local retries. Independently check a local patch and approve an optional GitHub verification label. | History and opt-in cancellation before dispatch. Other controls stay in the CLI. | Simulation only. |
| 5.1 — [Workflow forecast](adr/0013-workflow-forecast.md) (implemented) | YAML profiles, open-issue eligibility and batch estimates only. | Saved path and next action or exclusion reason. | No change. |
| 5.2 — [Local candidate](adr/0014-local-workflow.md) (experimental) | One explicit issue, structural specification gate, isolated worker and separate operator verification. | Profile, check timeline and test counts. | No change. |
| 5.3 — [Workflow drafts](adr/0015-workflow-drafts.md) (experimental) | Opt-in verification, refresh, approval, create-only publication and PR readback. | Approval requests, PR links, head changes and observed checks. | No change. |
| 5.3.1 — [Journal-first dashboard](adr/0016-private-dashboard-evidence.md) (experimental) | Prioritize journal evidence over historical scans. | Counters, issue budgets, per-card and global workflow progress and optional verified diffs. | No change. |
| 5.4 — [Independent model review](adr/0017-independent-model-review.md) (proposed) | A local, different-model review of a candidate after deterministic checks, with findings tied to the reviewed SHA. Codex stays the fallback until a labeled evaluation. | Review findings per candidate, shown only after the review exists. | No change. |
| 5 — Reference workflow (target) | Compose validation/build/review/acceptance using configuration across multiple repositories, without ADL runtime dependency. Compare useful outcomes, interventions and onboarding effort. | Multi-repository daily workflow; waiting work, human decisions and artifact links. | Verifiable aggregate flow metrics only where evidence exists. |

Dashboard publication must be a deliberately public projection, not a dump of the journal or arbitrary work-item content. Local/private work remains private; refuse incomplete scans as complete and keep unpublished/unknown values distinct from zero. The public workflow creates a fresh simulation database per build; it does not publish persistent local history or imply operational state. The public dashboard never authorizes or triggers execution. The private local dashboard only sends validated operator requests to the trusted service; no control bypasses policy. Later metrics can identify recurring failures and inform reviewed improvements; automatic edits to policies or agents are not implied.

Additional source and action adapters follow demand. Azure DevOps is a future source, not a prerequisite to the first usable release.

See [workflows](workflows.md), [scheduling simulation](scheduling-simulation.md) and the [ADR index](adr/README.md).
