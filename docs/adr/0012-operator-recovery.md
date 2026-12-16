# ADR-0012 — Explicit recovery and verified label transitions

- **Date:** 2026-12-16
- **Status:** Proposed, implemented experimentally

## Context

[ADR-0008](0008-local-work-mode.md) prevented duplicate dispatch by reserving each issue once. That protected uncertain writes but left no supported way to retry a local failure. [ADR-0009](0009-independent-patch-validation.md) covered blocked drafts only. Operators also need to verify local results without granting publication rights.

## Decision

Keep recovery under the private work session lock. An unknown outcome blocks its target. A human selects the expected remote observation. Confirm a draft only with matching branch, repository, base and recorded commit. Require both an absent ref and empty PR history for an absence decision. A partial effect or unavailable provider stays unknown. Never retry a write during reconciliation.

An operator may queue a new local-only attempt against the latest eligible terminal attempt. Keep the previous attempt and evidence. Reserve at most three generations per issue, including cancellations. Bind the queue entry to the live issue and policy. Only a separate explicit command can dispatch it. Dashboard cancellation is opt-in and limited to pending entries. It cannot interrupt external work.

Check a prepared local patch against its pinned base without granting draft authority. A target may explicitly configure one existing GitHub label to signal successful verification. Require the latest exact check ID, explicit label approval and fresh policy, artifact, readiness and base checks. Record the request before writing. GitHub label addition does not offer an atomic comparison with issue content. Recheck the result and treat ambiguous writes as unknown. No label removal, merge, issue closure or implicit publication.

## Alternatives considered

- Expiring unknown attempts like simulated leases could repeat a successful remote write after a timeout.
- Reusing an attempt ID would mix different patches and approvals. Each rearm therefore creates a new generation.
- Exposing execution and approvals through the browser would expand the local write surface. The only optional web action cancels a queued retry using the same conditional journal update as the CLI.

## Consequences

A single workstation remains the trust boundary. The first rearm upgrades the legacy unique issue key to an issue and generation pair in one transaction. Keep CLI and browser controls separate from public reports. The local work journal holds execution history only. Running work cannot be cancelled. An unconfirmed effect continues to block the repository. See the [operator procedure](../operations.md#operator-recovery) and [decision diagrams](../workflows.md#operator-recovery).
