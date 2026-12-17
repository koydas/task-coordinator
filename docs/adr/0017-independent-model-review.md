# ADR-0017 — Independent candidate review by a local model

- **Date:** 2026-12-17
- **Status:** Proposed (iteration 5.4). Nothing described here is implemented.

## Context

Passing tests did not catch every defect in the pilot. In the [iteration 5.2 pilot](../mac-pilot.md#iteration-52--issue-30-on-2026-12-16) on [repo-orchestrator #30](https://github.com/koydas/repo-orchestrator/issues/30), the independent environment passed 155 base and 157 candidate tests, and the 25 Markdown links were valid. Two editorial defects still escaped the checks:

- The requested short checklist was about 1,100 words.
- Historical counts were worded in the present tense instead of as counts at pinned revisions.

Operator inspection found both. The automated checks did not.

Review today is a hosted service. Codex (`chatgpt-codex-connector`, started by an `@Codex review` comment) exhausts the operator's quota. The goal is to replace it, if measurements justify it, with a review by a local model. A profile can already list `review` after `publish-draft` (see [rules](../rules.md#workflow-profile-version-1)), but no adapter implements it. [ADR-0005](0005-action-adapter-contract.md) forbids prompts, model selection and PR review in the core. [ADR-0009](0009-independent-patch-validation.md) and [ADR-0014](0014-local-workflow.md) provide independent checks, and [ADR-0015](0015-workflow-drafts.md) provides human-approved publication. None of them reviews content.

## Decision

### Placement

Implement `review` as an action adapter. The core only schedules the action, reserves it, records its structured result and applies the profile order. It never builds a prompt, chooses a model or interprets the review text (ADR-0005). The operator selects the engine and model in the private work policy, as for implementation. A review outcome is `success`, `failure`, `cancelled` or `unknown`, plus evidence references. A completed review reporting findings is a successful run with findings, not a failed run.

### Tools first

Run `review` only after the deterministic checks have passed for the same candidate. That means the current `work-check` or `work-validate` evidence: pytest on the pinned base and candidate, and the staged Markdown check. A model review that precedes or replaces them would spend scarce local inference on defects a tool finds for free. Without current passing evidence, `review` is refused and nothing is recorded as reviewed. A review never overrides a failed check.

### Independence

The reviewer is not the model that implemented the candidate. The adapter compares the recorded implementation engine and model with the configured reviewer and refuses the same pair. It also refuses a run whose implementation model is unknown. A different engine with the same underlying model is not independent. The reviewer gets a read-only workspace: the pinned diff, the issue specification as untrusted input, the tool evidence and the changed files. It has no write, push or label authority. Prompt and model output are untrusted data (ADR-0005).

The first reviewer to measure is `gpt-oss:20b`. The [harness-bench study](https://github.com/koydas/harness-bench/pull/7), preregistered before its data, found 39 resolved runs out of 90 for `gpt-oss:20b` against 24 out of 90 for `qwen3:14b` on code tasks. The mean block difference was +5.0 with T = 3, above the study's threshold. This is a reason to try it. It does not show that it can review. Reservations:

- Two levers changed at once: the model, and `reasoning_effort` from `none` to `low`, because gpt-oss cannot disable reasoning. The gain cannot be attributed to one of them.
- The seed is not honored at T > 0. The `check-seed` verdict failed for this pair, and runs are not reproducible.
- The gain is concentrated on four JSON-escaping tasks (20/36 against 8/36). On the six other tasks it is 19/54 against 16/54, within noise.
- The task is writing code, not judging a diff. Review quality is unmeasured.
- Known risks include token-repeat aborts (5/90 against 2/90) and out-of-task edits, including test files (5 runs). The review workspace is read-only for this reason.

### Evidence

Record each review in the journal as a distinct event, bound to the reviewed commit or tree SHA, the patch digest, the check evidence, the reviewer engine and model, the policy and the profile. Findings are structured: location, severity, a short claim and a quote of the changed text. The adapter discards a finding that is not anchored in the diff. A later head change makes the review stale and it supports nothing. As with checks, only the latest review for a candidate counts.

A review event grants no authority. It does not publish, label, approve or merge. A clean review does not replace a human decision.

### Pull request comment

The coordinator does not post findings automatically. After human approval, the operator can post one comment on the draft PR, using the same pattern as `work-approve` in ADR-0015. The approval names the attempt and review ID. The coordinator rechecks the current head against the reviewed SHA, creates the comment (create-only, no edit or delete) and records the approval before the remote write. An uncertain result becomes `unknown` and blocks that repository until reconciliation. Without approval, findings stay in the private journal and dashboard.

### Pilot motivation as a test case

The review prompt and its first evaluation use the #30 pilot as a fixture: a candidate that passes tests but is too long and uses the wrong tense. Success on that single case is not sufficient evidence.

### Replacing Codex

Codex stays the safety net, and the operator keeps triggering it at their discretion, until the local reviewer is measured. The replacement criterion has three parts:

1. Build a labeled set from historical Codex P0 and P1 threads on koydas PRs, or from the review suite of [autonomous-dev-loop](https://github.com/koydas/autonomous-dev-loop), if it fits (its suitability is unverified). Each case has the diff, the known defect and clean controls. Fix the decision rule before running the model, as harness-bench did.
2. Measure recall on P0 and P1 defects and the false-positive rate on controls, over several runs given the unseeded sampling.
3. Withdraw Codex from a repository only after the local reviewer meets the threshold. Mark the decision in a new ADR. This ADR sets no threshold number.

## Limitations

- Discovery reads issues only, not pull requests. A review needs the exact candidate, so it works from the local attempt in the journal or a PR known from a recorded draft. It does not find PRs opened by others, and it does not see review threads already on a PR.
- Ollama runs one agent at a time (see [operations](../operations.md)). A review queues behind implementation on the same backend.
- The Mac must be on and awake. A review interrupted by sleep is `unknown`, and it is not retried silently.
- A local model's review is bounded by its context window. Large diffs are refused instead of truncated.
- The structural specification check and the review cannot replace human judgment of completeness and meaning.

## Alternatives considered

- **Review in the core:** rejected by ADR-0005. It would tie the deterministic core to one model and prompt.
- **Keep Codex as the only reviewer:** rejected because of the quota. Kept as the fallback.
- **Same model as the implementer reviews its own patch:** rejected. It shares the blind spots that produced the defect and it breaks independence.
- **Skip the tools and rely on the review:** rejected. Tools are deterministic and cheap, and the pilot showed that the review complements them without replacing them.
- **Post findings automatically on the PR:** rejected. It would publish unvetted model text under the operator's account and would waste the human gate.
- **A larger or hosted model as reviewer:** deferred. It adds cost or sends private code off the machine, which this decision avoids. Reconsider after measurement.
- **Choose gpt-oss:20b by decision now:** rejected. The harness-bench result concerns code generation. The choice stays configurable until the labeled set exists.

## Consequences

Iteration 5.4 will need an adapter, a result schema, journal events, a policy field for the reviewer and the approval command. No schema migration is planned for the decision itself. The labeled evaluation set is a prerequisite to any removal of Codex, and it is separate work.
