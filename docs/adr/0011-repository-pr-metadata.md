# ADR-0011 — Generate draft titles and descriptions from the target repository

- **Date:** 2026-12-15
- **Status:** Proposed, implemented experimentally
- **Extends:** [ADR-0005](0005-action-adapter-contract.md), [ADR-0009](0009-independent-patch-validation.md) and [ADR-0010](0010-refresh-moved-base.md)

## Context

[PR #29](https://github.com/koydas/repo-orchestrator/pull/29) published a verified design change under the generic title `Implement issue #13`. Its text omitted the changed documents and the 155 base and 157 candidate checks. The publisher supplied fixed strings to GitHub even when a target might have its own template.

## Decision

The trusted GitHub publisher owns draft metadata. Both direct publication and human-approved recovery use the same deterministic renderer before pushing. Read ordinary blobs from the pinned base commit, including the **new** base after a refresh. A candidate cannot introduce its own publication instructions.

Resolve the title and description independently. Prefer the target's PR template, then explicit formats in contribution guides, then a generated summary based on the issue title and the actual Git diff. Preserve repository checklists. A title pattern in a template is a Task Coordinator convention. The supported formats and selection rules are in the [operating guide](../operations.md#draft-titles-and-descriptions).

Report only independent pytest counts available for this publication. The trusted approval path already checks the binding to the exact candidate tree and base. A normal direct run has no such evidence. Say so explicitly. Keep local execution details, private input text, logs, test environment paths and approval identifiers out of the PR. Keep the draft and human review requirements.

## Alternatives

- Fixed strings lose issue context and repository-specific review requirements.
- Letting the coding agent compose the final PR can conflate agent assertions with independent results.
- Inferring every rule from prose or arbitrary repository scripts makes behavior unpredictable. Recognize explicit formats and leave policy enforcement to the repository.

## Consequences

A malformed selected input or unresolved template choice can block the draft before push. The renderer uses versioned files from the target itself. It does not discover inherited account templates, translate arbitrary prose, evaluate server-side rulesets or execute template code. Reviewers still assess coverage and complete outstanding checklist items. Existing PRs are unchanged.

See the [pilot incident and replay](../mac-pilot.md#incident-involving-a-generic-title-and-missing-test-evidence).
