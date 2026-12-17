# GitHub provider — discovery and authorized operations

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

Discovery has no write authority. The trusted work adapter uses the authenticated GitHub CLI for separate operations. A publication request can create a dedicated branch and a [draft PR](operations.md#draft-titles-and-descriptions). The label path below applies only to a prepared local patch.

## Verified label write

```mermaid
sequenceDiagram
    participant O as Operator
    participant C as Coordinator
    participant J as Private journal
    participant G as GitHub
    O->>C: work-transition with attempt, validation ID and label
    C->>J: Verify latest local check and policy binding
    C->>G: Read existing label, issue and default branch tip
    alt Evidence or live input differs
        C-->>O: Stop before write
    else All checks pass
        C->>J: Record label_requested
        C->>G: POST one label to the issue
        C->>G: Read back the issue after successful POST
        alt Expected label and original inputs confirmed
            C->>J: Record labelled
        else Write or confirmation uncertain
            C->>J: Record unknown and block target
            O->>C: work-reconcile with expected label
            C->>G: Read issue without repeating POST
        end
    end
```

The adapter preserves existing labels. GitHub can change between checks and the write. Reconciliation confirms the observation only when removing the approved label from the observed input reproduces the original digest. An unavailable provider or a mismatch leaves the target blocked. See [operator recovery](operations.md#operator-recovery).

See [simulation](simulation.md) and [rules](rules.md).

The [private workflow forecast](operations.md#forecast-a-workflow) uses the existing authenticated open-issue reader only for repositories bound by the profile and allowed by policy. It excludes pull requests and does not fetch reviews, CI or acceptance evidence.

For [local workflow preparation](operations.md#prepare-and-check-one-workflow-issue), the trusted adapter fetches the exact issue and excludes PRs. The input digest covers number, status, title, body and sorted labels. Workflow verification rechecks that digest, readiness, default branch name and remote tip before and after testing. These operations read GitHub without writing a branch, PR or label.

## Workflow PR observation

Before workflow publication the adapter checks for an existing branch and any PR with the same source branch. The publisher uses the pinned metadata renderer and create-only Git lease. A returned PR URL is checked against the repository. A fresh PR read must confirm an open draft with the expected number, source and target repositories, branch names and approved head SHA. A missing or inconsistent response after a possible write yields an unknown outcome.

**Prerequisite:** GitHub CLI 2.48 or newer, because the check-run read uses `gh api --paginate --slurp`. With an older CLI the observation stops with a message naming this requirement and records nothing; run `gh --version` and upgrade.

For a confirmed workflow PR, `work-observe` reads the recorded PR number and paginates GitHub check runs at the observed head. Duplicate IDs, inconsistent head SHAs and incomplete counts fail the observation. Pending runs and completed conclusions are counted separately. Zero runs means no evidence. Legacy commit statuses and branch protection requirements are outside this snapshot.
