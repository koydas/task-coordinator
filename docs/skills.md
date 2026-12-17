# Skills and execution boundaries

Skills make recurring operations repeatable and clarify their inputs, outputs and allowed scope. They are portable, versioned instructions loaded by an adapter; they are not a security boundary and cannot expand permissions. The coordinator does not parse a skill to decide eligibility.

## Reference action skills

The first `implement-ticket` skill is [packaged for the local Claude Code adapter](../src/task_coordinator/skills/implement-ticket/SKILL.md); it is not an authorization mechanism. It directs workers to the isolated test interpreter and in-memory checks. The adapter separately [checks staged Markdown](operations.md#worker-checks). The remaining actions are illustrative, not built-in stages. A non-code process may define entirely different skills.

| Skill | Inputs and result | Allowed changes | Prohibited by default |
| --- | --- | --- | --- |
| `refine-ticket` | Work-item snapshot → specification draft, acceptance criteria and unresolved decisions | Return a draft for a human or separately authorized provider transition | Repository changes, approval, silently changing agreed scope |
| `implement-ticket` | Approved specification and authorized target/revision → candidate patch, checks and evidence references | Explicitly scoped source, tests and affected documentation | Coordinator policy, credentials, protected paths, CI/dependencies unless explicitly approved; weakening tests or acceptance criteria; merging |
| `review-ticket` | Specification, candidate revision and check evidence → structured findings and proposed verdict | Read and analyze only; produce review evidence | Editing code/tests, approving unverified evidence, merging |
| `fix-findings` | Verified findings and candidate revision → scoped correction and fresh checks | Changes needed for the named findings, within original authorized scope | New feature work, unrelated refactors, weakening checks, changing a rule or retry budget |

Keep independent review separate from implementation. A review or correction refers to the exact candidate revision; changed artifacts need fresh evidence. Actions without sufficient evidence stop or escalate rather than widening scope.

## Regression evidence for ticket fixes

Isolated workers can miss instructions installed on a developer's machine. The packaged skill supplies the regression requirements before untrusted ticket data for every target. For confirmed defects, document the symptom, reproduction, known cause and expected behavior. Include the fix and verification steps in the repository documentation. Identify the automated test and show the original failure and subsequent pass in the handoff. Reuse existing coverage when it reproduces the defect.

If the target excludes necessary files or a check cannot run, report `NEEDS_REVIEW` and the missing evidence without widening access. This is an instruction to the worker. The coordinator does not enforce it as a publication gate. Review the actual evidence independently.

For Markdown changes, check links in their destination document, including quoted examples. Identify commands that were denied or unavailable in the handoff. A reviewer can then [test the retained patch independently](mac-pilot.md#repeat-the-comparison-without-calling-claude). The pilot predates these explicit Markdown instructions.

If the base moves, the coding agent must stop. For an eligible blocked draft, the operator runs [work-refresh](operations.md#refresh-after-the-default-branch-moves), reviews the new parent and diff, then makes a fresh approval decision. A previous approval or worker summary cannot authorize the new tree.

Run `pytest -q tests/test_work.py -k ticket_prompt` to verify that the requirements reach workers across targets even when a ticket asks to skip testing.

## Draft metadata handoff

The worker follows contribution conventions and reports actual checks. The publisher selects and fills the [repository template](operations.md#draft-titles-and-descriptions) from the verified base. It uses the Git diff and approved validation counts. It never parses the worker's narrative into a test verdict. Reviewers complete repository checklists and assess CI separately. See [ADR-0011](adr/0011-repository-pr-metadata.md).

## Operator commands and worker handoff

The [packaged skill](../src/task_coordinator/skills/implement-ticket/SKILL.md) instructs the worker to stop after reporting changes, tests, skipped checks and denials. The following decisions stay with the operator even when an issue requests them.

| Situation | Operator authority |
| --- | --- |
| Workflow candidate | Only the operator runs `work-prepare` and later `work-check --workflow`. Local-only evidence cannot authorize a label or draft. |
| Workflow draft | Only the operator may run `work-approve --workflow` with a draft-specific validation and explicit publication flag, then `work-observe` to read the PR. |
| Legacy local patch | Run `work-check` against a reviewed patch. Only the newest successful local check can support `work-transition` with a configured label. |
| Blocked draft | Run `work-validate` or `work-refresh`, then explicitly authorize `work-approve` for that revision. |
| Unknown outcome | Use `work-reconcile` to compare an expected observation with GitHub. Never infer success from the worker summary. |
| New attempt | Use `work-rearm` and then `work-retry` or `work-cancel` with the new ID. Only cancellation is available on the opt-in private dashboard. |

See [operator recovery](operations.md#operator-recovery) and [ADR-0012](adr/0012-operator-recovery.md). Run `pytest -q tests/test_documentation.py` to compare the packaged instructions and operating guide with the registered commands.

## Operator review of blocked drafts

The worker reports denied operations and proposed checks. It must never validate its own handoff through the coordinator or approve publication. The operator reviews the actual diff, chooses trusted test files, checks the baseline and candidate evidence, and decides whether to release one draft. A ticket cannot grant that authority. See the [recovery procedure](operations.md#recover-a-blocked-draft). This procedure is separate from evaluating the worker's free-form summary.

## Contributor skills for Task Coordinator itself

- `deliver-iteration`: select one vertical slice, define exit criteria, implement only its authorized scope, run offline tests, update docs and dashboard where the new evidence warrants it. No unapproved architectural changes or unrelated refactors.
- `add-adapter`: implement against the existing typed boundary and add contract tests for authorization, failure, timeout, isolation and recovery. Do not add domain logic to the core or introduce dependencies without justification/review.
- `update-dashboard`: expose only implemented, observable behavior; distinguish unknown, incomplete, simulated and real results. Use the shared portfolio visual language and avoid leakage of private data. Do not add runtime effects or invent metrics.
- `new-adr`: document a genuine architectural decision, alternatives and consequences; preserve the prior decision history and require human approval before changing protected policy.

Contributor skills and remaining action skills are proposed; install host-specific copies only when needed. Maintain one canonical instruction set and synchronize copies mechanically if multiple hosts require them.

## Enforcement belongs to the executor and trusted policy

An action configuration references a skill and an independent authorization policy. The trusted dispatcher resolves known versions of both before running an adapter; content from a work item or candidate branch is data, not policy. Keep trusted rules, skills, execution budgets and authorization settings outside an agent's writable workspace.

Before enabling code-changing agents, provide each attempt with an isolated workspace and narrowly scoped credentials; prevent unmediated external writes. A trusted publishing step verifies the candidate patch against the target, explicit allowed paths/operations, protected paths and relevant evidence. Reject changes outside the approved scope; sensitive exceptions require a separate deliberate authorization. Read-only review receives no write access. No automatic merge is implied by any skill.

The skill describes what an agent *should* do. The runner's permissions, containment, check gates, bounded attempts and deterministic scope checks determine what it *can* do. This distinction preserves ADL's lessons without reproducing its implementation.

See [ADR-0005](adr/0005-action-adapter-contract.md) and [architecture](architecture.md).

The experimental work adapter enforces a trusted path allowlist and protected-path/size/type checks in a separate Git index. These are structural, not semantic checks: independent review of tests, behavior and secrets remains necessary. See [local work mode](operations.md).

The 5.1 workflow forecast loads no worker skill. Profile action names describe a proposed path and cannot select a prompt, tool or executable. The packaged implementation skill retains its existing execution boundary.
