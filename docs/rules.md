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

Rules are read from a local JSON or YAML file. Each rule requires `name`, `status`, `required_tags` (an array of strings), and `action` (an action name). The example label `ai-ready` is illustrative; it is not created automatically.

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

The GitHub adapter paginates open issues in one repository or all public owned, non-fork, non-archived, non-disabled repositories. It excludes pull requests. The CLI reads optional `GITHUB_TOKEN`; API rate limits and failures still apply. Preview runs once without dispatch. File and parse errors stop preview. The preview rule schema has no comprehensive validation. The separate simulated scheduler persists local attempts in SQLite. A suggested action is **not** evidence that it ran or that it is authorized to run.

## Separate work policy

The [work policy example](../config/work.example.json) defines exact repositories, allowed paths, readiness and session limits. The foreground worker evaluates its own open-issue rule. A preview match cannot select an adapter or authorize a write.

Each repository may specify `verified_label`. Omit the field or set it to `null` to disable the transition. This label must differ from `ready_label` even ignoring case. Configure it before checking the patch because the validation binds the policy. See [approval requirements](operations.md#verify-a-local-patch-and-approve-a-label).

## Example outcome

An open issue labeled `ai-ready` matches the example rule and receives `["analyze"]`. An open issue labeled only `bug` receives `[]`. These are illustrative examples, not live repository results.


## Workflow profile version 1

With the work extra installed, `--rules` and `--config` also read YAML (.yaml or .yml) with the existing JSON fields. See [preview rules](../config/rules.example.yaml) and [work policy](../config/work.example.yaml). Use unique string keys and quote values such as "on" that PyYAML would otherwise interpret as booleans.

The separate [workflow example](../config/workflow.example.yaml) requires YAML, integer `version: 1`, nonempty `profiles` and a nonempty `repositories` mapping from exact authorized repository to profile name. Repository identity ignores case. Unknown fields, duplicate bindings and missing profiles fail validation. Every profile has two mandatory lists without duplicates:

- `required_tags` adds exact labels to the policy readiness label. An empty list adds no restrictions.
- `actions` lists planned actions in order. Start with `validate-spec`. Each of `implement`, `verify`, `publish-draft`, `review` and `transition` requires its predecessor. Optional `observe-acceptance` requires an earlier `publish-draft`. Shorter profiles can stop early. No action name grants execution rights.

The forecast sorts by repository and numeric issue number. Unknown outcomes block the repository. Previous attempts exclude the issue. Missing labels, running or selected repositories, global concurrency (including the backend cap) and the configured ticket limit explain other exclusions. Limits estimate a fresh batch. No remaining live budget is inferred.

## Specification requirements

Version 1 also accepts an optional `required_sections` list. A forecast can omit it. Local workflow preparation requires at least one distinct, trimmed section name and the profile prefix `validate-spec`, `implement`, `verify`. Later actions grant no rights. The example requires Goal and Acceptance criteria.

The issue must remain open with the readiness label, all additional tags, a nonblank title and a body of 1 to 65,536 characters containing visible text. Each required heading must occur exactly once at Markdown document level. The raw heading text is compared case-insensitively. Before the next top-level heading, include paragraph or list text beyond an empty checkbox. Quoted paragraphs and fenced code cannot supply the required content. This is a structural check. Humans still assess completeness and meaning.

## Workflow draft permission

The optional target boolean `workflow_drafts` defaults to false. Configure it in the private work policy before preparation. The profile must also contain `publish-draft`. Both conditions allow a draft-specific check. Only [explicit approval](operations.md#approve-and-observe-a-workflow-draft) of its latest validation ID can initiate publication. A label, issue body, skill or forecast cannot grant this permission. The flag is specific to workflow attempts. The separate legacy direct-publish CLI retains its own authorization contract.
