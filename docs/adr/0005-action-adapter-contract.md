# ADR-0005: Delegate execution to interchangeable action adapters

- **Date:** 2026-12-15
- **Status:** Proposed

## Context

Coding agents, independent reviewers, scripts and APIs have different capabilities and trust boundaries. Reimplementing their behavior in the coordinator would reproduce ADL's complexity and narrow applicability.

## Decision

An action is a named, explicitly configured operation delegated to a registered adapter. Its request contains a stable operation identity, source work-item reference, authorized target, input revision, instruction/operation reference and policy limits. Its structured result distinguishes success, failure, cancellation and unknown outcome; includes an error classification where applicable and artifact/evidence references.

Adapters declare supported operations and recovery/idempotency capabilities. Do not interpret free-form model text or a successful exit code as verification of policy requirements. A configured independent check or acceptance gate must have relevant, fresh evidence before a protected transition can occur.

For code-changing operations, provide an isolated attempt workspace, scoped credentials, explicit allowed targets/operations and bounded runtime. Keep trusted coordinator configuration outside agent control. Do not log secrets or grant arbitrary shell execution from untrusted ticket text. Actions can require approval; merge to a protected branch is not implicitly authorized.

Do not implement LLM prompts, model selection, code generation or PR review in the coordinator core.

## Alternatives considered

- Native coding/review stages: tightly couples the core to one use case.
- Unstructured command execution without a result contract: makes safe scheduling and recovery unreliable.

## Consequences

Agents and scripts become interchangeable subject to their capabilities. Each adapter must demonstrate safe failure and recovery behavior before enabling external effects. The experimental Claude Code implementation adapter is in place per ADR-0008; [ADR-0009](0009-independent-patch-validation.md) and [ADR-0012](0012-operator-recovery.md) cover independent checks before specific approvals. General adapter registration and business acceptance remain separate.
