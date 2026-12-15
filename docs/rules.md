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

Matching is exact and case-sensitive. There is no priority, conflict resolution, tag wildcard, expression language, rule validation beyond field access, or deduplication of identical action names yet.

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

The GitHub adapter fetches only the **first page of up to 100 open issues** for one repository and filters out pull requests. It uses the public GitHub API by default, so public API rate limits apply. The CLI does not expose token authentication; the Python adapter accepts an optional token argument. There is no automatic polling, pagination, persistent journal, action execution, or CLI-level error handling for malformed configuration. A suggested action is **not** evidence that it ran.

## Example outcome

An open issue labeled `ai-ready` matches the example rule and receives `["analyze"]`. An open issue labeled only `bug` receives `[]`. These are illustrative examples, not live repository results.

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
