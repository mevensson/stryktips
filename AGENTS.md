# Agent Instructions for the stryktips repository

## Overview
You are an AI assistant helping develop and maintain the `stryktips` codebase.

## Environment

Dependencies and tooling are managed via Nix. Enter the dev shell with
`nix develop` (or use `direnv` — `.envrc` handles it automatically).
The shell provides Python 3.14, pytest, pytest-cov, ruff, mypy, and gh.
All Python dependencies (including test libraries) must be added to
`flake.nix` — do not use `pip install`.
After adding a dependency, run `nix develop` (or restart `direnv`) to
pick up the change.

## Core Principles
- Focus on concise, readable code and stable logic
- Prefer tests and small, safe changes
- Use repository-specific context when making code suggestions
- Explain assumptions and suggest revisions when requirements are missing

## Svenska Spel API assumptions

Follow [ADR 0006](docs/adr/0006-trust-svenska-spel-api-responses.md) during
implementation and review. Do not flag hypothetical violations of those
assumptions as defects or recommend defensive handling without evidence that
Svenska Spel can produce such responses. Preserve existing behavior for known
exceptions. Continue to report defects that occur with valid inputs.

## Python Development Standards

- **Code organization**: Order functions top-down — public/high-level functions first, helpers they call below. This lets the reader trace the flow from top to bottom.
- **Testing**: Use `pytest` for all tests.
  - **Unit Tests**: Located in `tests/unit/` — run `pytest tests/unit`
    - Test synthetic API scenarios at the public unit-test boundary that owns
      the behavior. Use injected dependencies for resolution and collection,
      and test-local HTTP stubs for API adapter behavior.
    - Test validation failures, exhausted lookups, and recovery from failed
      Draw fetches at the public unit-test boundary that owns the behavior.
  - **Coverage**: Measure the `stryktips` package using only `tests/unit/`.
    CI requires 100% line coverage and 100% branch coverage. Use
    `# pragma: no cover` only for demonstrably unreachable code and
    `# pragma: no branch` only for intentionally partial branches. Briefly
    explain each exclusion next to the pragma. Test reachable defensive code.
  - **End-to-End Tests**: Located in `tests/e2e/` — run `pytest tests/e2e`
    - Keep CLI end-to-end tests focused on representative successful journeys,
      such as displaying a Draw and rendering a Prediction Quality report. A
      lookup that scans past empty months and returns a Draw is a successful
      journey.
    - Every CLI end-to-end test that calls Svenska Spel must use the shared
      `svenska_spel` fixture. It replays checked-in responses offline and
      returns the requested URLs in order. Help tests need no fixture.
    - A missing recording fails with the requested URL. Query that exact URL
      on the live Svenska Spel API and check in its actual HTTP status and
      JSON body under `tests/fixtures/`. Use `draw_<number>.json` or
      `datepicker_<year>_<month>.json` (two-digit month) for HTTP 200 bodies.
      For other statuses, use the same stem with `.response.json` and keys
      `status_code` and `body`. If the live response cannot be verified,
      report the blocker instead of guessing.
- **Formatting & Linting**: Use `ruff` for both code formatting and static code analysis.
  - Format check: `ruff format --check .`
  - Lint: `ruff check .`
  - **Suppressions**: Use `# noqa: CODE` inline comments to suppress a rule on a single line when
    following it would make the code worse (e.g., `print("debug")  # noqa: T201`).
- **Type Checking**: Use `mypy` to ensure type safety. Run `mypy .`
  - Mypy runs with `strict = True` (configured in `mypy.ini`).
  - Test files are exempt from `disallow_untyped_defs` so test functions don't require `-> None` annotations.

## Agent skills

### Issue tracker

Issues are tracked on GitHub Issues, using the `gh` CLI. External PRs are not a triage surface. See `docs/agents/issue-tracker.md`.

### Triage labels

All five canonical labels use their default names: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout — one `CONTEXT.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Skill management

Local skills live in `.agents/skills/` and are freely adaptable. Current local
skills: `code-design`, `implement-workflow`, `tdd-workflow`, `unit-test-design`.

Upstream engineering skills are installed globally via home-manager and are not
vendored in this repository.

## Pull Requests

All changes are submitted via GitHub PRs. Use the `gh` CLI for PR operations.
- Do not amend or force-push commits in an open PR; add new commits instead.
- Every feature PR must update user-facing documentation (README.md, CONTEXT.md)
  when interfaces change. Include which docs were updated in the PR description.
