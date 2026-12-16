# ADR-0009 — Validate and approve a retained patch without another agent run

- **Date:** 2026-12-15
- **Status:** Proposed, implemented experimentally

## Context

In the [Mac pilot](../mac-pilot.md), one retained patch contained a broken Markdown link. Later, an explicitly requested draft was blocked by two Bash denials even though independent checks passed. A fresh agent run can produce different content. Clearing the journal loses evidence and risks duplicate effects.

## Decision

Keep the [initial denial behavior](0008-local-work-mode.md). Allow a separate operator action only for a published-intent attempt blocked before commit by Bash denials with one successful agent result and a scoped, nonempty patch. Keep the original attempt ID. A separate [moved-base recovery decision](0010-refresh-moved-base.md) extends this path for a confirmed pre-push block. Other blocks, local-only attempts, failures and unknown outcomes remain ineligible.

1. Reconstruct the Git tree from the trusted index. Match the exact binary diff to the private patch and check current policy. Run operator-selected pytest files on separate exports of the pinned base and candidate, using the same interpreter. No agent participates.
2. Append validation events under the journal lock. Record the test selection, interpreter, counts, timestamp and identity of the intent, input, policy, trace, patch, parent and tree. Only the latest successful validation can be approved. A new validation immediately supersedes older evidence, even if interrupted.
3. Require the human operator to supply the attempt, validation ID and explicit publication flag. Recheck the evidence and default branch. Create the commit from the verified tree and parent. Record the approval and commit before remote writes. The existing publisher rechecks readiness, issue content and base SHA, creates an absent branch only and requests a draft. Preserve uncertain effects as `unknown`.
4. Expose results in private status and a private, read-only HTML snapshot. Keep the [public projection](0007-operational-control-surface.md) independent of all real journals.

## Relationship to local checks

[ADR-0012](0012-operator-recovery.md) reuses the pinned comparison for prepared local patches through `work-check`. Local checks record `checked`, while draft validations record `validated`. Only the latter can support draft approval. A local check may support an explicitly configured verification label.

## Alternatives

- Rerunning the agent would invalidate earlier checks and spend another inference budget.
- Trusting a pasted test summary would disconnect evidence from the candidate.
- Automatically publishing on green tests would skip the human decision about denied commands and coverage.

## Consequences

This is an operator-controlled recovery path on one trusted workstation. A validation ID selects evidence, it does not authenticate a person. Local account access protects the journal. The coordinator cannot judge whether the selected tests are sufficient. Temporary trees and a reduced environment do not sandbox test code. Review the patch and trust the repository, interpreter and dependencies before validation.

This decision does not change normal publication without a denial, authorize merges, enable general retries or add support for arbitrary test runners. See the [operating procedure](../operations.md#recover-a-blocked-draft).
