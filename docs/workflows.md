# Workflows and data flow

## Intended end-to-end flow

```mermaid
flowchart TD
    A[Azure DevOps / future providers] -->|Fetch work-item snapshots| B[Provider adapter]
    B --> C[Normalize work items]
    C --> D[Deterministic rule evaluator]
    D --> E{Matching rule?}
    E -->|No| F[Skip]
    E -->|Yes| G[Idempotency and execution journal]
    G --> H{Already processed or active?}
    H -->|Yes| F
    H -->|No| I[Action adapter]
    I --> J[Agent / script / API]
    J --> K[Record outcome and references]
    K --> G
```

**Implementation status:** Only the deterministic rule evaluator exists today. All other boxes are proposed components, not operational integrations.

## Decision semantics (implemented)

The evaluator receives a `WorkItem` with `source`, `external_id`, `status`, and a set of `tags`. A `Rule` has `name`, required `status`, required `tags`, and an `action`. A rule matches when status is equal and every required tag is present. Multiple rules can match; the evaluator returns matching action names in rule order. No API calls or side effects occur.

## Reliability considerations (planned)

Use stable idempotency keys, explicit retry bounds, execution leases for concurrency and append-only audit records. Re-read external state before irreversible actions when freshness matters.

## GitHub discovery (implemented, limited)

`fetch_open_issues(owner, repository, token=None)` reads up to 100 open issues from one repository, excludes pull requests, and maps GitHub `state` to `WorkItem.status` and label names to `WorkItem.tags`. Authentication is optional for public repositories; callers may pass a token for authorized API access. This is not yet connected to a scheduler or CLI, and does not paginate.

## Read-only rule preview (implemented)

Run `task-coordinator preview OWNER/REPO --rules config/rules.example.json`. The CLI reads open GitHub issues, loads a local JSON `rules` array (`name`, `status`, `required_tags`, `action`), and prints each issue with `suggested_actions`. Matching is exact on status and requires all configured tags. Unmatched issues have an empty list. No actions execute, no issues change, and no journal is written. Example label `ai-ready` is illustrative, not assumed to exist in repositories.

For exact matching rules, JSON examples and limitations, see [Rule configuration](rules.md). For the GitHub API request and sequence diagram, see [GitHub provider](github-provider.md).

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
