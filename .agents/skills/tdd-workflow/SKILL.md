---
name: tdd-workflow
description: >-
  Use when the user asks you to implement a new feature, add functionality, or
  develop something new. Also use when the user asks you to fix a bug or defect.
---

# Test-Driven Development (TDD) Workflow

The Test-Driven Development (TDD) Workflow is used to step by step implement a feature, by first writing a failing test (red), then making it pass (green), and finally refactor.

To start the workflow you need an **end goal** that shall be implemented. The **end goal** shall be supplied by the caller of the skill. If you don't have an **end goal** ask the user for it.

Another precondition is that all unit tests passes.

## Step 1 - Decide next step

You start each iteration by deciding on the **next step** that takes you closer to the **end goal**.

The **next step** shall be testable by a single unit test.

Two common strategies are:
- **Top down** - Start at the top of the code and work down to the bottom.
- **Bottom up** - Start at the bottom and work up to the top.

Use the same strategy for each iteration.

## Step 2 - Write a failing unit test (red)

Delegate to the `implementer` subagent to write a unit test for the *next step*.

**Note**: this step is mandatory, and a failing end to end test is **not** a failing unit test.

**Sub agent prompt**
- Include a description of **next step**.
- Specify that a single unit test shall be written for it using the /unit-test-design skill.
- Ideally no implementation files shall be change. One exception is dummy implementation that are required for the code to compile. For example if the goal is to test the add(int, int) function, and the function doesn't exist it's ok to create a dummy implementation of it that always returns 0.
- The test shall fail in the expected way. For example if the test calls add(2, 1) it shall trigger an assert that 0 != 3.
- When the test has been implemented and fails as expected, the sub agent shall finish by creating a commit with the changes. The commit message shall start with "Red: ".

## Step 3 - Make the test pass (green)

Delegate to the `implementer` subagent to make the test pass.

**Sub agent prompt**
- Point to the commit that added the unit test.
- Specify that the goal is to change the implementation so that the test passes.
- No changes to the test is allowed.
- All unit tests shall pass not just the new one.
- When all unit tests pass, the sub agent shall finish by create a commit the changes. The commit message shall start with "Green: ".

## Step 4 - Refactor

**Mandatory:** Start this step immediately after every Green commit and complete it before proceeding to Step 5, even if the **end goal** appears to be met.

- Never skip a review, even for trivial changes.
- Never defer a review to a later iteration or combine reviews across iterations.
- If there are no findings to address, skip only the refactoring commits.

### Review the latest change

Delegate the review to the `reviewer` subagent. Provide the Red and Green commit hashes for the current iteration. Leave out the **end goal**, the **next step**, and your explanation of the changes so the reviewer can assess them independently.

**Sub agent prompt**
- Review the tests and implementation changed in both commits and the surrounding code.
- Look for design problems the changes reveal or worsen, such as growing responsibilities, duplication, or misplaced abstractions.
- Follow related code as needed to understand those problems. Recommend larger refactorings when warranted and explain how each finding relates to the latest change.
- The result shall be a description of the **review findings**.

### Triage the findings

Decide which findings should be fixed using the rules below, and create the **triaged review findings** with the findings that should be fixed now.

Rules:
- No new functionality.
- No bug fixes:
  - Bugs introduced in the current session shall be added to **end goal**, and fixed in another iteration.
  - Preexisting bugs shall be added to **preexisting bugs list**.
- Technical debt should in general be fixed, especially if it's large and/or crosscutting.
- Let the design problem determine the scope of the refactoring, even if it spans multiple modules.
- Don't reject a finding just because the underlying problem predates this iteration.

### Handle the review comments

Delegate to the `implementer` subagent to handle the **triaged review findings**.

**Sub agent prompt**
- The **triaged review findings**.
- All findings must be fixed.
- A separate commit shall be made for each finding. The commit messages shall start with "Refactor: ".

## Step 5 - Check if **end goal** has been reached

**Precondition:** Complete the review and triage in Step 4 for the current iteration and address all **triaged review findings** before evaluating the **end goal**.

Evaluate if the **end goal** has been reached. If the **end goal** has not been reached, do another iteration of Step 1 to 4.

If the **end goal** has been reached:
* Summarize what has been done.
* Show **preexisting bugs list** and ask the user what to do with it.
