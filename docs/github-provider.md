# GitHub provider — read-only discovery

The first provider targets personal GitHub repositories, including those owned by `koydas`. Azure DevOps is deferred and remains a possible future provider.

## Discovery

`fetch_open_issues(owner, repository, token=None)` calls GitHub's REST `GET /repos/{owner}/{repo}/issues?state=open&per_page=100` endpoint. GitHub's issues endpoint can include pull requests, so the adapter excludes records containing `pull_request`.

```mermaid
sequenceDiagram
    participant U as User / CLI
    participant G as GitHub REST API
    participant N as Normalizer
    participant R as Rule evaluator
    U->>G: GET open issues (up to 100)
    G-->>N: Issue and pull-request records
    N->>N: Filter PRs, map state and labels
    N-->>R: WorkItem snapshots
    R-->>U: Suggested actions as JSON
```

The provider maps issue number to `owner/repository#number`, state to `status`, and label names to `tags`. The rule evaluator does not know GitHub-specific response shapes.

## Boundaries and operational behavior

This adapter only reads. It does not modify labels, comments, issue state, or pull requests. It fetches one repository at a time and does not paginate. API failures are not yet retried or handled with a dedicated CLI error contract. Network requests use a 15-second timeout.

The CLI currently uses unauthenticated requests; public GitHub API limits apply. The underlying adapter accepts an optional token for authorized API access, but this is not exposed by the CLI. Never commit tokens.

See [rule semantics](rules.md) and [workflow overview](workflows.md).

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
