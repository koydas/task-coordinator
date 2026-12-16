# ADR-0007: Separate local operational control from public observability

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

A public dashboard can demonstrate what the coordinator observed and decided, but cannot serve as the operational UI for authorized multi-repository work. Users should create tickets in their existing provider and run a single coordinator; requiring a second backlog, separate per-repository workflows, or manual agent launches would undermine its usability.

## Decision

Separate three surfaces:

- External work-item provider: authoritative backlog, business lifecycle and decisions.
- Private local operations dashboard: current source snapshot, eligibility, scheduling capacity, attempts, results and explicit operator requests to the coordinator's trusted service boundary.
- Public GitHub Pages: static, redacted read-only reporting; never an execution or authorization surface.

The dashboard starts as a local, loopback-bound read-only surface on the single-instance Python/SQLite architecture. [ADR-0008](0008-local-work-mode.md) supersedes the original sequencing: explicit foreground CLI work comes first. Share presentation components or report projections when practical, but separate local data and control endpoints from the public build. Keep CLI access; the UI and CLI invoke the same trusted coordinator operations as those contracts become available.

Expose only implemented controls. Real execution defaults to disabled/paused until explicitly configured and enabled. Operator commands are policy-validated, authorized, revision-aware, bounded and audited; they may not bypass scheduling limits, protected paths or required approval gates. Pause prevents new claims, not necessarily existing external effects. Cancel/retry/rearm semantics depend on the adapter's evidence and reconciliation contract; an unknown effect remains unknown until verified. Never store provider credentials in the browser or publish the local execution journal. Local mutating requests require authentication and origin/CSRF safeguards; remote access and multi-user deployment are deliberately deferred.

A source-side label such as `ai-ready` expresses eligibility only, not blanket permission. Keep business decisions in the source provider; any authorized provider transitions are mediated by trusted service logic.

## Alternatives considered

- GitHub Pages as an interactive control panel: it is public and stateless; adding credentials or direct write controls violates the public/private boundary.
- Only CLI forever: simple, but makes operational triage across repositories unnecessarily cumbersome.
- A separate task management application: duplicates source lifecycle and introduces synchronization problems.
- Remote dashboard/control service now: additional identity, network and deployment complexity without evidence of need.

## Consequences

Usable daily operation without replicating the backlog; public portfolio evidence can mature separately from private runtime state. The local dashboard must grow incrementally and accurately report mode, freshness, blocked work and control availability. Provide private CLI attempt visibility before enabling real effects; the interactive dashboard follows per ADR-0008. A [private HTML snapshot](../dashboard.md#private-work-snapshot) now exposes real attempt outcomes. The [loopback dashboard](../dashboard.md#local-operations) provides read-only refresh. An optional cancel endpoint is limited to queued retries under [ADR-0012](0012-operator-recovery.md). See [operating guide](../operations.md).
