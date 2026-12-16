# Workflows and data flow

## Target reconciliation loop

```mermaid
flowchart TD
    A[Discover external work-item snapshots] --> B[Normalize]
    B --> C[Evaluate deterministic rules]
    C --> D{Eligible and authorized?}
    D -->|No| E[Explain skip]
    D -->|Yes| F[Check journal and capacity]
    F -->|Already handled or no capacity| E
    F -->|Reserve attempt durably| G[Recheck current eligibility]
    G -->|Stale or revoked| E
    G -->|Current| H[Delegate to action adapter]
    H --> I[Record outcome and evidence]
    I --> J{Authorized transition?}
    J -->|Yes| K[Recheck and apply through provider]
    J -->|No| L[Wait / escalate / retry by policy]
    K --> A
    L --> A
    E --> A
```

The full reconciliation behavior is planned. The simulated reservation round remains no-op; the separate experimental work CLI performs bounded real implementation attempts and optionally creates draft PRs. Unknown effects block the target and are not automatically retried. Effects with an uncertain outcome are reconciled before any retry; they are not assumed to have failed. The external system remains authoritative for work-item lifecycle.

## Recover a draft after a Bash denial

```mermaid
flowchart TD
    B[Blocked draft with retained patch] --> V[Check scope and compare base and patch tests]
    V -->|Failed or interrupted| H[Keep blocked and inspect evidence]
    V -->|Passed| A{Human approves validation ID?}
    A -->|No| H
    A -->|Yes| R{Evidence and live inputs current?}
    R -->|Changed issue or evidence| H
    R -->|Base advanced before push| M[Record moved base and consume approval]
    M -->|Operator runs work-refresh| F[Pin tip and reapply original patch]
    F -->|Conflict or invalid ancestry| H
    F -->|Clean application| V
    R -->|Yes| T[Read pinned PR template and contribution conventions]
    T --> N[Fill missing sections from issue and verified diff]
    N -->|Ambiguous or invalid metadata| H
    N -->|Ready with test evidence| P[Push verified commit to absent branch]
    P -->|Confirmed| D[Create draft PR]
    P -->|Uncertain| U[Unknown outcome blocks repository]
    D -->|Uncertain| U
    D -->|Confirmed| J[(Private journal)]
    U --> J
    H --> J
    J --> W[Private dashboard snapshot]
```

Both publication paths use the [same renderer](operations.md#draft-titles-and-descriptions). Direct drafts without validation disclose the evidence gap. After a [base refresh](operations.md#refresh-after-the-default-branch-moves), validation includes a second live check and issues a new ID only on success. The CLI records each review step. No recovery edge returns to the coding agent. See [operator commands](operations.md#recover-a-blocked-draft) and [ADR-0009](adr/0009-independent-patch-validation.md).

## Operator workflow

Work remains in the external backlog. The user makes a ticket eligible according to its configured status/label, and a running coordinator will reserve and delegate authorized operations automatically within capacity. The user inspects waiting work, attempts, evidence and required decisions in the private local operations dashboard; acceptance and merge remain with the source provider or explicit authorized transitions. The public Pages dashboard is a read-only projection. See [operating guide](operations.md).

## Example: software development (illustrative, not built in)

| Observed work-item state or labels | Configured action | Example next business state after verified result |
| --- | --- | --- |
| Draft | Validate specification | Ready or needs clarification |
| Ready | Implement via a coding agent | In review |
| In review | Independent review and checks | Awaiting acceptance or changes requested |
| Changes requested | Correct findings within the policy budget | In review |
| Awaiting acceptance | No automatic action unless explicitly configured | Human decision |

A repository may use labels rather than statuses. Actions, transitions, review requirements and limits are configuration and adapter concerns. The coordinator does not infer a transition from an agent's natural-language response. A failed or missing check must not satisfy a configured evidence gate. Human merge/acceptance can be required without embedding software-specific logic in the core.

The same reconciliation loop can run documentation audits, controlled scripts or other work unrelated to development.

### Illustrative future central configuration

The following shape is a design example, not a supported configuration schema. The implementation currently accepts only the JSON rule file documented in [rules](rules.md). The concrete schema and execution policy will be validated when trusted execution adapters are implemented; local simulation limits are CLI flags.

```yaml
sources:
  - provider: github
    owner: koydas
execution:
  allowed_repositories:
    - koydas/task-coordinator
    - koydas/ai-dev-tools
    - koydas/repo-orchestrator
  max_concurrent: 3
  max_per_repository: 1
rules:
  - match:
      status: open
      tags: [ready-for-dev]
    action: implement
actions:
  implement:
    adapter: claude-code
    instruction: implement-ticket
    max_attempts: 3
```

The example declares eligibility for implementation only; it does not authorize merging or automatic transitions. Those require separate explicit policies.

## Implemented behavior: read-only preview

The GitHub source adapter discovers paginated open issues for one repository or all public owned non-fork/non-archived/non-disabled repositories. Pull requests are excluded. The evaluator receives a `WorkItem` with source, external ID, status and tags. A rule matches exactly when the status equals and all required tags are present. All matches appear in file order with explanations.

```bash
task-coordinator preview koydas --all --rules config/rules.example.json
```

The preview is read-only and its matches are not authorized execution plans. A separate local [scheduling simulation](scheduling-simulation.md) reserves no-op attempts. The independent [local work mode](operations.md) has its own explicit repository policy, readiness label and real journal. It supports one configured implementation action rather than the full illustrative workflow.

See [current rule semantics](rules.md), [simulation](simulation.md), and [ADR-0004](adr/0004-reconciliation-loop.md).
