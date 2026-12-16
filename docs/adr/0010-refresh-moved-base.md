# ADR-0010 — Reapply retained patches after the default branch advances

- **Date:** 2026-12-15
- **Status:** Proposed, implemented experimentally
- **Extends:** [ADR-0009](0009-independent-patch-validation.md)

## Context

The [#13 incident](../mac-pilot.md#incident--main-advanced-after-approval) showed that an unchanged diff can produce different repository contents after an unrelated merge. The provider must remain authoritative for the issue and branch. A previously approved validation cannot authorize a different parent.

## Decision

Allow an operator to invoke `work-refresh` under the existing journal lock after the publisher confirmed a moved base before push. Keep the issue reservation and append review events. This applies to an initial publication with a retained local commit and to an independently approved patch. Never use it to retry an unknown remote effect.

1. Check the original target, intent, trace, base, index, artifact and current path restrictions. For an existing validation, preserve its source binding and require at least the same test files. Check live issue identity, readiness and default branch name.
2. Fetch the exact new revision and require a descendant of the original base. Apply the original diff in a disposable Git index. Never shift the original checkout, resolve conflicts automatically or ask the agent to regenerate a solution.
3. Recheck paths, modes and size. Save the new diff separately. Compare independent pytest results on the new base and candidate. Repeat the integrity and live input checks before issuing a new validation ID.
4. An operator must review the regenerated diff and explicitly approve that ID. Rebuild the candidate from the original artifact and recorded parent, compare the evidence and commit the verified tree. Retain the final live publication checks and absent-branch protection. Another advance can block publication again.

## Alternatives considered

- Reusing a previous approval would authorize content outside the verified tree.
- Rebasing in place could disturb the trusted index and destroy the original comparison.
- Retrying the coding agent would generate a new candidate with new costs and uncertain differences.
- A three-way merge could introduce changes requiring a human resolution decision.

## Consequences

The command reads GitHub and stores additional local Git objects, evidence and logs. It never pushes. A conflict, rewritten history, changed specification, failed suite or second move leaves no approvable result from the refresh. Review the upstream changes before running trusted tests. The final remote check and GitHub writes are separate operations, so this does not provide a transactional lock on the default branch. See the [operator procedure](../operations.md#refresh-after-the-default-branch-moves).
