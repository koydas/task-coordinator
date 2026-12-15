# GitHub provider — read-only discovery

GitHub is the first source integration. Azure DevOps remains a future adapter.

## Discovery

`fetch_open_issues(owner, repository, token=None)` paginates open issues from a repository, excluding records containing `pull_request`. `fetch_owner_issues(owner, token=None)` paginates repository discovery for an owner and scans owned repositories, excluding non-public repositories (including unknown visibility), forks, archived and disabled repositories.

```mermaid
sequenceDiagram
    participant U as User / CLI
    participant G as GitHub REST API
    participant N as Normalizer
    participant R as Rule evaluator
    U->>G: Discover repositories and paginate open issues
    G-->>N: Issue and pull-request records
    N->>N: Filter PRs, map state and labels
    N-->>R: WorkItem snapshots
    R-->>U: Suggested actions as JSON
```

The current provider maps issue number to a lowercase canonical `owner/repository#number` (GitHub owner and repository names are case-insensitive), state to `status`, labels to `tags`, and the optional issue title to display metadata. Titles do not affect matching or scheduling identity. The evaluator does not know GitHub-specific response shapes.

## Operational behavior

The current owner discovery targets public owned repositories. The optional `GITHUB_TOKEN` environment variable is passed to the adapter for authenticated requests. API failures are not yet retried or handled through a dedicated error contract, and network requests use a 15-second timeout. A scan can fail without returning partial results.

No label, issue, comment or PR mutation is supported. Discovering a repository does not authorize future execution on it. Later write-capable integrations require scoped credentials and explicit target/operation authorization.

See [simulation](simulation.md) and [rules](rules.md).
