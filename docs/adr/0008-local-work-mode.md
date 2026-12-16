# ADR-0008: Deliver the local work command before the interactive dashboard

- **Date:** 2026-12-15
- **Status:** Proposed (experimental implementation, local Claude pilot completed through patch preparation)

## Context

A usable coordinator must let an operator start an authorized session from one
workstation. Iteration 2 simulated scheduling; waiting for an interactive
dashboard before enabling work delays the feedback that informs the UI. ADR-0007
remains the authority for public/private boundaries, but its dashboard-first
sequencing is superseded.

## Decision

Use a foreground CLI session, explicitly enabled, with an exact local target
allowlist, readiness rule, per-session ticket budget, global concurrency and
one active operation per repository. Initially delegate only implementation to
Claude Code, defaulting to the existing Claude login with an explicit local Ollama model option. Limit local inference to one concurrent session; never automatically pull or fall back to a paid model. Separate the trusted Git/provider publisher from the agent workspace,
validate the patch against locally configured paths and protected files, recheck
live issue and base before publication, and create draft PRs only when separately
enabled. The default plan has no external writes. An agent's exit and patch
are not independent review evidence.

Use a **separate real attempt SQLite journal** and single-session file lock.
Reserve once per issue before invoking the adapter; repeated polling/restart
does not repeat attempts. An interrupted or uncertain effect blocks the target
rather than expiring like a simulated lease. The operator inspects the journal
and remote effects. [ADR-0012](0012-operator-recovery.md) adds explicit rearm. Polling still cannot retry an issue.
Single-workstation operation is the boundary; there is no distributed lock.

Keep logs, patches, source, input digest and artifact references private. Use
a native restricted workspace sandbox and no GitHub credentials in the agent
environment. This does not establish hostile-code isolation: validate the actual
Mac sandbox, use trusted repositories and do not enable unattended publication
until an end-to-end test succeeds. Independent checks, review, merge and
business lifecycle transitions remain separate.

## Patch retention and verification

The [macOS pilot](../mac-pilot.md) exposed two independent failure modes.
Rejecting every denied tool call lost a usable local diff. Treating a successful
agent result as proof of correctness would have missed a broken link.

For the local Claude Code adapter, preserve a nonempty, scope-checked patch
after a single successful result with only Bash denials. Record a warning and
return `prepared` locally or `blocked` if publication was requested. Stop before
committing in both cases. Reject incomplete or ambiguous results, other denials
and denied runs without a patch. Keep the command details in the private trace.

Following [ADR-0005](0005-action-adapter-contract.md), separate artifact creation
from verification. Compare a candidate and its unchanged base using equivalent
dependencies. Record what ran, skipped checks and remaining uncertainty in the
review. The original pilot used a manual comparison. [ADR-0009](0009-independent-patch-validation.md) adds a separate operator-run check and explicit draft approval for this specific block.
A passing check on one patch cannot be reused for a regenerated patch.

## Alternatives

- Dashboard-first (previous delivery order): delays real workflow feedback.
- Enable a complete built-in development pipeline: recreates ADL's fixed flow.
- Unrestricted agent auto-push/merge: cannot enforce scope or recovery.

## Consequences

The CLI is the first private control surface; a dashboard can be driven by
observed outcomes in the next slice. Real results do not enter the public
simulation dashboard. The first adapter is intentionally narrow; additional
actions can follow without adding a fixed software pipeline. The first recovery controls are documented in [ADR-0012](0012-operator-recovery.md). See [operating guide](../operations.md).
