# GitHub-wide read-only simulation

## Run

```bash
python -m pip install -e '.[dev]'
task-coordinator preview koydas --all --rules config/rules.example.json
```

The command discovers public, non-fork, non-archived repositories owned by `koydas`, fetches **all pages** of their open issues, excludes pull requests, normalizes status and labels, and evaluates the configured rules without modifying GitHub. `GITHUB_TOKEN` is optional and can raise GitHub API rate limits; do not commit tokens. The CLI also supports `preview koydas/repo` for a single repository.

## Rule contract

Each JSON rule has `name`, `status`, `required_tags`, and `action`. A rule matches when status equals the issue state and every required label is present. Matching is case-sensitive. All matches are reported, in rule order. The example `ai-ready` label is not created automatically.

## Report

The JSON output includes `issues_scanned` and `results`. Each result contains the lowercase canonical GitHub issue identifier, status, optional title, labels, suggested action names and `matches`. The CLI includes the evaluated rule catalog (names, status, required labels and action names). Each match identifies the rule and explains the status/required-label conditions. Unmatched issues remain visible with empty matches. This preview is a **rule simulation**, not an authorized execution plan. The separate [scheduling simulation](scheduling-simulation.md) consumes a completed preview and persists local no-op reservations.

```mermaid
flowchart LR
  A[GitHub owner] --> B[Discover repositories]
  B --> C[Paginate open issues]
  C --> D[Exclude pull requests]
  D --> E[Normalize status and labels]
  E --> F[Match configured rules]
  F --> G[JSON report with reasons]
```

## Limitations

Only explicitly public repositories are scanned; private or unknown visibility, forks and archived repositories are skipped. GitHub rate limits and API errors can stop the scan; no retry or partial-results checkpoint exists. This preview command performs no polling, agent execution or external mutation. The [work CLI](operations.md#operator-recovery) has separate permissions. Local SQLite simulation scheduling is available as a separate command. Rules have no priority or conflict resolution. The report describes what **would** match, not what has run. The [dashboard](dashboard.md) publishes a static projection from a completed public-only preview, not raw journal or agent data.
