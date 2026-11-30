# Development Workflow

## 1. Working model

Use one development machine, one Pi coding agent, one repository, and one Ralph loop.

The user chooses/reviews scope and manually commits changes. The coding agent must not commit, push, merge, or independently expand the backlog.

## 2. Working sequence

1. Read the PRD and relevant technical documents.
2. Read the selected ticket and its dependencies.
3. Inspect existing code and tests before editing.
4. Implement only the ticket's stated scope.
5. Add/update tests and run the relevant test suite.
6. Report files changed, decisions made, commands/tests run, and results.
7. Identify unresolved issues or work that should become a separate ticket.
8. Stop for user review.

A ticket is complete only when acceptance criteria are met and required tests pass. If blocked or tests fail, leave it unchecked and record the reason.

## 3. Ticket requirements

Every implementation ticket should contain:
- ID and concise title.
- Goal/context.
- Scope.
- Explicit non-goals.
- Dependencies.
- Acceptance criteria.
- Required tests.
- Expected deliverables.
- Manual review notes where useful.

Tickets should be narrow enough for one focused agent session. Avoid broad tickets such as "build the backend."

## 4. Ralph loop rules

The Ralph loop may:
- Read the local backlog/checklist.
- Select the next eligible unchecked ticket in sequence.
- Start a fresh Pi session with project instructions and that ticket.
- Run checks and collect a report.
- Mark a ticket complete only when acceptance criteria and tests pass.
- Stop after an iteration limit or on a blocker.

The Ralph loop must not:
- Commit or push Git changes.
- Merge branches.
- Broaden ticket scope.
- Mark a ticket complete merely because code was written.
- Continue past a failed prerequisite or unresolved integration issue.

Keep the first Ralph script simple. Prove the manual ticket workflow before adding orchestration.

## 5. User review and Git

The user reviews diffs, tests, and agent reports, then makes commits manually. Prefer small commits aligned with completed tickets. One active implementation stream is sufficient.

## 6. Testing philosophy

Tests should be understandable and inspectable. Agent reports must include test names/commands and useful output summaries, not only "all tests passed."

Use small deterministic fixtures:
- Temporary Parquet files for data-access tests.
- Small known input arrays/dataframes for analytical calculations.
- Temporary SQLite databases for persistence tests.
- API tests that do not depend on the complete real data lake.
- Frontend tests for component behaviour and configuration handling.

The real lake may be used for manual integration checks, but routine automated tests must not require it.

## 7. Documentation updates

When a ticket changes a module boundary, API contract, data model, deployment behaviour, or major dependency, update the relevant design document in the same ticket. Do not update every document for trivial code changes.
