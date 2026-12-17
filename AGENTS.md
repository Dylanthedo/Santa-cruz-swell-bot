# Santa Cruz SwellBot project instructions

Build for small rental skiff fishing near Santa Cruz Municipal Wharf. Follow docs/DESIGN.md and the approved phase. Phase 1 covers configuration, data contracts, CLI validation, tests and documentation only. Wait for explicit approval before Phase 2. Never commit or push without authorization.

- Use Python 3.12, uv and the src/swellbot package. Type all functions. Keep modules independently testable across macOS, Linux and Windows. Prefer the standard library where practical. Avoid unnecessary dependencies and paid AI services.
- Use Pydantic for validation, safe YAML loading for preferences, HTTPX for future requests and SQLite for history. Keep credentials out of source, config examples, logs and fixtures.
- Never fabricate weather, endpoints or coordinates. Preserve source, issue time, retrieval time and validity interval. Keep observations distinct from forecasts. Use aware timestamps, UTC for comparisons and IANA zones for local calendar windows.
- Normalize wind and gusts to knots, wave height and chop to feet, visibility to nautical miles. Keep all limits configurable. Never treat unknown values as calm.
- Assess each window independently over its full duration using worst conditions. Apply BLOCKED for confirmed significant marine hazards, UNKNOWN for missing, stale or conflicting critical evidence, NOT_IDEAL for preference breaches and FAVORABLE only when all checks pass. Follow the precedence in docs/DESIGN.md.
- Personal preferences cannot establish boating safety. Never promise safe conditions.
- Keep tests offline and deterministic. Update tests and documentation with behavior changes. Before handoff run `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .`. Report failures and remaining uncertainty.
