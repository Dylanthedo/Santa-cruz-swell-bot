# Deployment preparation only

**Release is blocked.** No production service, automatic startup, external delivery or credential provisioning is part of this milestone.

## Offline inspection

1. Record the candidate Git SHA and confirm a clean worktree. Use the existing Python 3.12 environment and locked dependencies. Run pytest, Ruff lint and Ruff format checks locally.
2. Preserve a private SQLite backup using the [recovery procedure](RECOVERY.md). Inspect a copy, keeping private coordinates out of shared output.
3. Run `uv run python -m swellbot.preflight --config config.yaml --database backup.sqlite3`. Exit 2 indicates missing or invalid prerequisites. Exit 1 means local checks passed with release still blocked. There is deliberately no successful release exit code.
4. Check the local archive report against expected dates and point. Preflight checks the configuration, database version, columns, SQLite integrity, foreign keys and readability of the latest assessment. It does not attest to every historical row, forecast quality or the relationship between current and historical settings.

## Hold and rollback

Stop on any failed check, stale or conflicting critical evidence, unexpected writes, credential exposure or any attempt to transmit data. Preserve diagnostics without credentials. For local rollback, stop foreground polling, retain the failing copy and select a separately verified prior checkout and known good backup. Repeat the offline checks before considering any restart. Do not rewind shared branches, migrate the only copy, replay the outbox or start a service.

## Decisions reserved for the owner

Confirm dated rental boundaries, representative source locations and model timing, regional hazard scope, freshness and local benchmarks. Review platform coverage, storage retention, costs and recovery objectives. Hosting, credentials, operational release, merges and outbound delivery each require explicit authorization. No approval can be inferred from a passing test, an empty alert feed or this checklist.

Preflight compares the three table definitions with a fresh in-memory schema, including primary, unique and foreign keys. Column-only copies and differently declared schemas fail closed even if SQLite reports no foreign-key violations. Use SQLite backup rather than recreating tables from query results.
