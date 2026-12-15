# Architecture

Task Coordinator is a lightweight service for deterministic coordination of external work. It is not a coding agent or a development pipeline.

## Ownership boundaries

| Component | Responsibility |
| --- | --- |
| Source adapters | Discover normalized external snapshots and (later, where explicitly authorized) apply provider-specific transitions. |
| Rule engine | Pure, explainable selection of eligible actions; no I/O or LLM calls. |
| Scheduler | Prioritize eligible work, enforce global/per-target concurrency and reserve execution capacity. |
| Executor | Delegate a reserved operation to a configured action adapter and capture its result. |
| Execution journal | Durable intent, attempts, leases, outcomes and audit references; not the external business lifecycle. |
| Action adapters | Execute specific operations through agents, scripts, CI or APIs; report structured outcomes and evidence references. |

External systems such as GitHub or Azure DevOps remain authoritative for work-item status, tags, and business decisions. Neither the coordinator nor an agent may silently widen its own authorization.

```mermaid
flowchart TD
    A[GitHub / Azure DevOps / other sources] --> B[Source adapters]
    B --> C[Deterministic rule engine]
    C --> D[Scheduler]
    D --> E[Executor]
    D <--> F[(SQLite execution journal)]
    E --> G[Action adapters]
    G --> H[Agents / scripts / CI / APIs]
    E --> F
    E --> I[Authorized external transition]
    I --> B
```

The diagram is the target architecture, not a claim of implemented components. The current CLI connects discovery and rule matching directly to a JSON preview.

## Operating model

Use a polling-based reconciliation loop initially; it observes external state, plans eligible actions, reserves work durably, delegates, records results, and observes again. No LLM participates in control-plane decisions. A central configuration declares providers, allowed execution targets, rules, action adapters and capacity; discovery alone never authorizes execution.

Execution and provider transitions are separate side effects. Re-read eligibility and authorization before dispatch and before external mutation. Persist effect intent before invoking an adapter, and reconcile uncertain outcomes rather than blindly retrying. Never claim exactly-once external effects without an adapter-specific idempotency or reconciliation contract.

For repository work, isolate each attempt's workspace, scope credentials to authorized targets and operations, and pin evidence to the relevant artifact/revision. A successful agent exit is not evidence of a valid result. Independent review and human acceptance can be required by configured policy.

## Initial deployment

A single Python service/process with SQLite and pluggable adapters. No message broker, distributed scheduler, LangGraph or microservices in the initial architecture. SQLite is the coordinator's execution store, not a replica of GitHub or Azure DevOps. Add distributed infrastructure only when single-instance capacity or availability is demonstrably insufficient.

## Roadmap

| Phase | Scope and exit criteria |
| --- | --- |
| 1 — Discover and preview (implemented) | Paginated read-only public GitHub discovery, pure status/tag rules and explainable suggestions. No external writes. |
| 2 — Durable scheduling | SQLite journal, stable action identity, leases, bounded attempts and global/per-target WIP. Simulated dispatch proves no duplicate claims across restarts. |
| 3 — Isolated execution | First action adapter, explicit target allow-list, timeouts, bounded retries and structured outcome/evidence. Validate recovery on a controlled target before enabling real effects. |
| 4 — Reconciliation and transitions | Periodic observation and explicit conditional provider transitions. Handle stale snapshots and ambiguous side effects without duplicate mutations. |
| 5 — Reference workflow | Configure an independent validation/build/review/acceptance flow across multiple repositories; no ADL runtime dependency. Measure success, interventions, setup effort and operational complexity. |

Additional source and action adapters follow demand. Azure DevOps is a future source, not a prerequisite to the first usable release.

See [workflows](workflows.md) and the [ADR index](adr/README.md).
