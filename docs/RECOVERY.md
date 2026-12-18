# Local recovery drills

Run `uv run pytest tests/test_recovery.py tests/test_service.py -q --durations=3` offline. A timeout is retried once, then the source is treated as unavailable. A failed SQLite outbox write must roll back the whole assessment. After reopening, the same run can be stored once. Two successful assessments in the same state must produce only one transition. A second foreground monitor using the same lock path must fail.

The bounded outage drill evaluates 48 half-hour ticks across a calendar change, persists 672 UNKNOWN assessments, copies the database with SQLite backup and opens that copy for integrity and foreign-key checks. One development run on macOS took about 0.06 seconds for that test. This is a small empty-feed fixture, not a forecast ingestion benchmark, hardware target or long-running reliability guarantee.

## Recovery procedure

1. Stop the foreground process with Ctrl+C. If a lock is held, locate the active process before proceeding. Never delete a live lock or database sidecars.
2. Preserve the original private database. Use SQLite backup to a new local file. If corruption is suspected, retain all originals and use a known good backup for recovery.
3. Verify the copy with SQLite quick_check, foreign_key_check and a read-only archived report. Confirm the last timestamp, location and count. If a check fails, keep polling stopped and investigate.
4. Retain the old path for rollback. Use a separate verified copy for any later approved run. Treat the interrupted interval as missing. Never replay the historical outbox for delivery.

Disk exhaustion, process kills, concurrent network filesystems and other operating systems still require separate validation. No automatic restart or external service is installed.
