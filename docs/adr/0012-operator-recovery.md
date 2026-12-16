# ADR-0012 — Explicit recovery and verified label transitions

## Decision

Keep recovery under the private work session lock. An unknown outcome blocks its target. A human selects the expected remote observation. Confirm a draft only with matching branch, repository, base and recorded commit. Require both an absent ref and empty PR history for an absence decision. A partial effect or unavailable provider stays unknown. Never retry a write during reconciliation.

An operator may queue a new local-only attempt against the latest eligible terminal attempt. Keep the previous attempt and evidence. Reserve at most three generations per issue, including cancellations. Bind the queue entry to the live issue and policy. Only a separate explicit command can dispatch it. Dashboard cancellation is opt-in and limited to pending entries. It cannot interrupt external work.

Check a prepared local patch against its pinned base without granting draft authority. A target may explicitly configure one existing GitHub label to signal successful verification. Require the latest exact check ID, explicit label approval and fresh policy, artifact, readiness and base checks. Record the request before writing. GitHub label addition does not offer an atomic comparison with issue content. Recheck the result and treat ambiguous writes as unknown. No label removal, merge, issue closure or implicit publication.

## Consequences

A single workstation remains the trust boundary. Keep CLI and browser controls separate from public reports. The local work journal holds execution history only. No automatic rearm, cancellation of running processes or blind replay of uncertain effects.
