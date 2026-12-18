# Santa Cruz SwellBot project instructions

Build for small rental skiff fishing near Santa Cruz Municipal Wharf. Follow docs/DESIGN.md and the approved phase. Phases 10–17 are authorized on dedicated development branches. Publish verified changes as draft PRs. Never merge, deploy, activate real notifications or incur additional costs.

- Use Python 3.12, uv and the src/swellbot package. Type all functions. Keep modules independently testable across macOS, Linux and Windows. Prefer the standard library where practical. Avoid unnecessary dependencies and paid AI services.
- Use Pydantic for validation, safe YAML loading for preferences, HTTPX for future requests and SQLite for history. Keep credentials out of source, config examples, logs and fixtures.
- Never fabricate weather, endpoints or coordinates. Preserve source, issue time, retrieval time and validity interval. Keep observations distinct from forecasts. Use aware timestamps, UTC for comparisons and IANA zones for local calendar windows.
- Normalize wind and gusts to knots, wave height and chop to feet, visibility to nautical miles. Keep all limits configurable. Never treat unknown values as calm.
- Assess each window independently over its full duration using worst conditions. Apply BLOCKED for confirmed significant marine hazards, UNKNOWN for missing, stale or conflicting critical evidence, NOT_IDEAL for preference breaches and FAVORABLE only when all checks pass. Follow the precedence in docs/DESIGN.md.
- Personal preferences cannot establish boating safety. Never promise safe conditions.
- Keep tests offline and deterministic. Update tests and documentation with behavior changes. Before handoff run `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .`. Report failures and remaining uncertainty.

## Token and context efficiency policy

1. Read AGENTS.md and docs/CURRENT_STATE.md first.
2. Retrieve only additional files relevant to the task.
3. Prefer git diff over rereading entire files.
4. Use deterministic scripts for repetitive tasks.
5. Select the needed API fields before bringing results into context.
6. Run tests locally and summarize failures.
7. Avoid verbose command output and repeated reports.
8. Track processed review IDs and commit SHAs.
9. Reuse verified results for unchanged inputs.
10. Avoid unnecessary subagents and duplicate reviews.
11. Keep routine completion reports under 100 words.
12. Keep docs/CURRENT_STATE.md under 500 words.
13. Exit immediately when no actionable work exists.
14. Batch related corrections into meaningful commits.
15. Avoid unnecessary documentation-only commits.

Never reduce test coverage, skip necessary verification, weaken safety requirements or compromise correctness to conserve tokens.
