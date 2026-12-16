# Rule configuration and dry-run semantics

Task Coordinator currently supports a **read-only** GitHub issue preview. This guide describes the behavior implemented in `src/task_coordinator/core.py`, `preview.py` and `cli.py`.

## Input and configuration

```json
{
  "rules": [
    {
      "name": "analyze-ai-issue",
      "status": "open",
      "required_tags": ["ai-ready"],
      "action": "analyze"
    }
  ]
}
```

Rules are read from a local JSON file. Each rule requires `name`, `status`, `required_tags` (an array of strings), and `action` (an action name). The example label `ai-ready` is illustrative; it is not created automatically.

## Matching contract

1. GitHub issue state is mapped to `WorkItem.status` (for the current connector, `open`).
2. GitHub label names are mapped to `WorkItem.tags`.
3. A rule matches if its `status` equals the issue status **and** every `required_tags` value is present in the issue labels.
4. Rules are evaluated in file order; **multiple rules can match**, and the preview returns all matching action names in that order.
5. Issues without matching rules remain in the output with an empty `suggested_actions` list.

Matching is exact and case-sensitive. There is no priority, conflict resolution, tag wildcard, expression language, rule validation beyond field access, or deduplication of identical action names in the matcher. The separate scheduler rejects ambiguous multiple matches instead of choosing one.

## Run locally

Install the package and development dependencies:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
task-coordinator preview koydas/task-coordinator --rules config/rules.example.json
```

The command prints JSON containing `id`, `status`, `labels`, and `suggested_actions` for each fetched issue. No action is executed and no issue is modified.

## Current limitations

The GitHub adapter paginates open issues in one repository or all public owned, non-fork, non-archived, non-disabled repositories. It excludes pull requests. The CLI reads optional `GITHUB_TOKEN`; API rate limits and failures still apply. Preview runs once without dispatch. It has no dedicated CLI error handling for malformed configuration. The separate simulated scheduler persists local attempts in SQLite. A suggested action is **not** evidence that it ran or that it is authorized to run.

## Separate work policy

The [work policy example](../config/work.example.json) defines exact repositories, allowed paths, readiness and session limits. The foreground worker evaluates its own open-issue rule. A preview match cannot select an adapter or authorize a write.

Each repository may specify `verified_label`. Omit the field or set it to `null` to disable the transition. This label must differ from `ready_label` even ignoring case. Configure it before checking the patch because the validation binds the policy. See [approval requirements](operations.md#verify-a-local-patch-and-approve-a-label).

## Example outcome

An open issue labeled `ai-ready` matches the example rule and receives `["analyze"]`. An open issue labeled only `bug` receives `[]`. These are illustrative examples, not live repository results.

