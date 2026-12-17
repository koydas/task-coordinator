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

The loop above is the target design. Today, an explicitly started foreground worker polls within a session budget. Only the operator can resolve uncertain outcomes, queue retries or approve a verification label. The [simulation](scheduling-simulation.md) has its own lease expiry rules.

## Operator recovery

```mermaid
flowchart TD
    U[Unknown outcome blocks repository] --> R{work-reconcile matches expectation?}
    R -->|Unconfirmed or partial| U
    R -->|Draft or label confirmed| Done[Record observed effect]
    R -->|No branch and no matching PR| N[no_effect]
    N --> A{Latest eligible attempt and budget left?}
    T[prepared / failed / no_changes / cancelled] --> A
    A -->|No| Stop[Stop without dispatch]
    A -->|Yes| Q[work-rearm creates a new queued ID]
    Q -->|work-cancel before claim| C[cancelled]
    Q -->|work-retry with explicit execution| G{Issue and policy unchanged?}
    G -->|No| Hold[Leave queued for cancellation]
    G -->|Yes and target available| W[Run one local attempt]
```

Only an uncertain draft operation can use the branch and PR absence check. A pending label write requires positive label evidence. Cancellation consumes a generation. No command above republishes a patch. See [operator recovery](operations.md#operator-recovery).

### Legacy local verification and approval

```mermaid
flowchart TD
    P[Prepared local patch] --> C[work-check on pinned base and candidate]
    C -->|Failed or interrupted| H[Inspect evidence and stop]
    C -->|Passed| V[Record checked event and validation ID]
    V --> A{Operator approves configured label?}
    A -->|No| L[Keep patch local]
    A -->|Yes| T[work-transition rechecks binding and GitHub]
    T -->|Stale or unauthorized| H
    T -->|Current| J[Record label request before write]
    J --> W[Add label and read back issue]
    W -->|Confirmed| D[labelled]
    W -->|Uncertain| U[Block target until work-reconcile]
```

A successful local check leaves the attempt in `prepared` with a `checked` event. Its validation ID cannot release a draft. The separate draft procedure below uses `work-validate` or `work-refresh` followed by `work-approve`.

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
    U -->|work-reconcile after inspection| J
    H --> J
    J --> W[Private dashboard and work-status]
```

All publication paths use the [same renderer](operations.md#draft-titles-and-descriptions). Direct drafts without validation disclose the evidence gap. After a [base refresh](operations.md#refresh-after-the-default-branch-moves), validation includes a second live check and issues a new ID only on success. The CLI records each review step. No recovery edge returns to the coding agent. See [operator commands](operations.md#recover-a-blocked-draft) and [ADR-0009](adr/0009-independent-patch-validation.md).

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

The following shape is a design example, not a supported configuration schema. Use [preview rules](rules.md) for matching and the separate [work policy](../config/work.example.json) for trusted targets, limits and optional labels. Simulation limits are CLI flags.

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

## Private workflow forecast (5.1)

```mermaid
flowchart TD
    A[work --workflow] --> B{Preview only and valid policy bindings?}
    B -->|No| Stop[Reject before authentication]
    B -->|Yes| C[Read open issues for bound repositories]
    C -->|Incomplete| Fail[Keep previous scan]
    C -->|Complete| D[Match required labels and inspect journal and capacity]
    D --> E[Report planned path and next action or reason]
    E -->|--save-preview| F[Private scan file]
    F --> G[Loopback dashboard]
```

Follow the [forecast procedure](operations.md#forecast-a-workflow) and [profile contract](rules.md#workflow-profile-version-1). Only the first action can be proposed. Later steps are conditional plans. No specification checks, reviews, transitions or acceptance observations run through this mode. The illustrative central configuration above remains future design.

## Local workflow candidate (5.2)

```mermaid
flowchart TD
    P[work-prepare with explicit issue and execution] --> G{Authorized profile, available target and valid live specification?}
    G -->|No| Stop[Stop before reservation]
    G -->|Yes and tooling ready| R[Reserve and record spec_passed atomically]
    R --> A[Recheck issue and run isolated local worker]
    A -->|No candidate| H[Inspect attempt and recovery options]
    A -->|Prepared| O[Operator inspects patch and selects trusted tests]
    O --> C[work-check with workflow and pinned live inputs]
    C --> T[Compare base and candidate and recheck inputs]
    C -->|Rejected| H
    T -->|Failed or interrupted| H
    T -->|Passed with local-only policy| E[workflow_checked on prepared attempt]
    E --> D[Private dashboard and work-status]
```

See [local preparation](operations.md#prepare-and-check-one-workflow-issue). This local-only case grants no remote authority. See the next diagram for an opted-in draft. Explicit rearm and retry require the workflow file for these attempts. Legacy attempts continue to use the original commands without the workflow option.

## Workflow draft publication (5.3)

```mermaid
flowchart TD
    A[Prepared workflow patch] --> C[work-check with workflow]
    C -->|Failure| Stop[Inspect and stop]
    C -->|Passed| P{Target allows workflow drafts and profile includes publish-draft?}
    P -->|No| L[workflow_checked stays local]
    P -->|Yes| D[draft_checked awaits operator]
    D --> H[work-approve with workflow, validation ID and publish flag]
    H -->|Invalid, stale or conflicting| Stop
    C -->|Base advanced| R[Operator runs work-refresh with workflow]
    H -->|Base advanced before push| R
    R -->|Reapplied and tested| P
    R -->|Failed| Stop
    H -->|Bound and authorized| J[Create verified commit and journal approval]
    J --> W[Recheck inputs, create absent branch and open draft]
    W -->|Stopped before push| Stop
    W -->|Uncertain or unconfirmed| U[Block target until work-reconcile]
    W -->|Exact draft confirmed| F[draft_pr]
    U -->|Draft confirmed| F
    U -->|Absence confirmed| N[no_effect]
    F --> O[work-observe reads PR and check runs]
    O -->|Complete| S[Private observation at head SHA]
    O -->|Incomplete| Stop
```

See [operator instructions](operations.md#approve-and-observe-a-workflow-draft). An observation never changes the attempt into an accepted business item. Review and bounded corrections are future work.

## Private dashboard projection (5.3.1)

```mermaid
flowchart TD
    J[Read journal snapshot] --> A[Prioritize current alerts and show attempt history]
    J --> I[Collect attempted issue IDs]
    S[Saved scan if available] --> F[Exclude attempted issues]
    I --> F
    S --> L[Configured limits at scan time]
    A -->|Newest workflow generation per issue| G[Workflow progress table]
    G --> P[Private loopback page]
    A --> P
    L --> P
    F -->|Collapsed below attempts| P
    A -->|Latest successful evidence and explicit show-patches| V[Check fixed location, size and digest]
    V -->|Valid UTF-8| D[Escaped diff in private page]
    D --> P
    A --> H[Static snapshot without patch text]
```

The projection reads local data only. See [journal-first review](dashboard.md#journal-first-review). The existing opt-in cancellation control remains independent.
