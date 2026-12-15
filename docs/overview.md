# Product overview

## Purpose
Task Coordinator is an independently deployable, provider-independent service intended to discover work items, select configured actions and track their execution. Initial target: Azure DevOps; possible future targets: GitHub and other APIs.

## What it does
1. Reads external work-item snapshots (planned).
2. Evaluates deterministic rules against status and tags (implemented).
3. Schedules and invokes explicitly configured actions (planned).
4. Records decisions, attempts, errors and outcomes (planned).

## What it does not do
- Replace Azure DevOps as the source of truth for ticket state.
- Run arbitrary agents automatically without explicit configuration.
- Implement a general-purpose workflow engine or duplicate ADL's coding/review loop.

## Current status
Only a Python package, CLI placeholder, rule evaluator, unit tests and CI workflow are implemented. No live provider calls, persistence, scheduler or execution adapters exist yet.

## First provider: GitHub

The initial implementation targets public repositories owned by `koydas`. A read-only GitHub adapter can fetch the first page of open issues from a specified repository, excluding pull requests, and normalize labels to tags. It does not yet scan all repositories or handle pagination. Azure DevOps is deferred.

## GitHub-wide simulation update (2026-12-15)

Read [the GitHub-wide simulation guide](simulation.md) for the current implementation: paginated public repository/issue discovery with `task-coordinator preview koydas --all --rules config/rules.example.json`, explanatory rule matches, and a JSON report. Earlier references to a 100-issue limit or lack of pagination describe the previous milestone and are superseded by this update. No agent actions or GitHub writes occur.
