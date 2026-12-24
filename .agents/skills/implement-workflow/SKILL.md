---
name: implement-workflow
description: Implement something using TDD.
disable-model-invocation: true
---

Implement a single ticket using the `tdd-workflow` skill.

## Process

### 1. Gather context

The argument is the GitHub issue number. Fetch its body, acceptance criteria, labels, and blocking edges. Derive a short slug from the issue title for the branch name.

### 2. Sanity-check the ticket

Before starting, verify two things:

- **Label check**: the issue must carry the `ready-for-agent` label. If it doesn't, flag it to the user — the ticket may need triage first.
- **Blockers check**: parse the "Blocked by" section in the issue body. For each referenced issue, check if it's closed. If any blockers are still open, list them and ask the user whether to proceed or wait.

Flag all problems at once, then wait for the user's decision. Do not proceed if blockers remain unresolved unless the user explicitly confirms.

### 3. Branch from latest main

Create a feature branch: `git checkout -b <slug>-<ticket>`. The slug is a short kebab-case descriptor from the issue title.

Push the branch to origin so the PR targets main.

### 4. Explore

Identify where the changes will go. Use the project's domain glossary vocabulary.

### 5. Decompose into scenarios

From the ticket, enumerate the distinct behaviors (scenarios) you need. Each scenario is one vertical slice.

Use the testing guidelines in `AGENTS.md` to determine whether each scenario qualifies for an e2e test. Record the scenarios and their test levels in a temporary checklist file.

### 6. Implement each scenario

Work through the checklist one scenario at a time:

1. If the scenario qualifies for an e2e test, write the test, verify that it fails for the expected reason, and commit it. For unit-only scenarios, go directly to step 2.
2. Run the `tdd-workflow` skill with the end goal of implementing the scenario.
3. Run the tests that verify the scenario, including the e2e test if applicable, and confirm they pass.
4. Cross off the scenario in the temporary checklist file.

### 7. Final verification

Run `ruff format --check .` and `ruff check .` and `mypy .` and `pytest` one last time as a safety net. Fix any issues.

### 8. Audit documentation

Check README.md, CONTEXT.md, and any other user-facing docs for references to interfaces this ticket changed. Update them if stale.

### 9. Push and create a PR

Push the branch and create a PR targeting main. The PR description must reference the issue (e.g. `Closes #<ticket>` or `Implements #<ticket>`). Include a brief summary of the changes.

### 10. Tell the user

Say the PR is ready for review. Provide the PR URL.
