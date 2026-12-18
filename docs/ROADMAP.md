# SwellBot development roadmap

[Issue #1](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/1) and draft PR #2 supply the experimental Phase 9 baseline at `1367d7c`. The branch chain starts at `phase-9-validation`, then `roadmap-10-17`. Each successive phase targets its predecessor for a focused diff. Review dependencies before integration. No merge is authorized.

Use Python 3.12, uv, strict Pydantic validation, UTC comparisons, Pacific calendar windows, SQLite and offline deterministic tests. Each checkpoint requires pytest, Ruff lint and format checks. Preserve the live UNKNOWN or BLOCKED restriction, independent full-window extrema, missing evidence and every confirmed hazard. Owner decisions are release gates. Continue independent engineering while those decisions are pending. No network notification delivery, paid services, deployment or automatic approval. Draft means implemented locally with tests and pending independent review.

## Phase 10 · Geographic configuration and evidence validation

Bind each requested point to a documented candidate area. Keep authorization separate from geometry.

- **Dependency** — Phase 9 point discovery and settings.
- **Requirements and acceptance** — Validate an optional simple polygon, dated source, expected zone and grid. Report missing, mismatched, exterior and edge evidence in history and CLI. Never grant live clearance.
- **Regression tests** — Invalid coordinates, crossing edges, interior, boundary, missing evidence, wrong zone or cell, hazard precedence.
- **Owner decisions** — Obtain dated operator limits and exclusions. Confirm which points and products represent the area.
- **Status** — [Issue #3](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/3) · Draft on phase-10-geography, based on PR #11.

## Phase 11 · Historical forecast accuracy tracking

Measure prospective significant wave height errors without look-ahead.

- **Dependency** — Phase 9 SQLite history and wave_pair.
- **Requirements and acceptance** — Match archived forecasts to comparable later observations. Deduplicate repeated runs. Show sample count, signed bias and mean absolute error in feet by lead time. Report insufficient evidence when unmatched.
- **Regression tests** — Wrong station, interval edges, duplicates, late retrieval, known error and empty archive.
- **Owner decisions** — Approve reference instruments, averaging periods and sample requirements before drawing conclusions.
- **Status** — [Issue #4](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/4) · Draft on phase-11-accuracy, based on PR #12.

## Phase 12 · Hazard coverage and uncertainty

Explain coverage separately for the two windows.

- **Dependency** — Phases 9–10 alert and geographic evidence.
- **Requirements and acceptance** — Report gaps, conflicts, stale inputs and known warnings per window, keeping snapshot checks distinct from forecast coverage. Preserve BLOCKED precedence.
- **Regression tests** — Partial intervals, gaps, stale records, conflicts and simultaneous outage and warning.
- **Owner decisions** — Confirm regional event catalog, freshness limits and evidence required for future coverage.
- **Status** — [Issue #5](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/5) · Draft on phase-12-uncertainty, based on PR #13.

## Phase 13 · Human-readable fishing reports

Summarize seven local dates without obscuring uncertainty.

- **Dependency** — Phase 12 stored assessments.
- **Requirements and acceptance** — Generate offline text for both local windows with worst measurements, units, times, sources, reasons and limitations. Identify historical output clearly.
- **Regression tests** — Missing values, late breaches, timezone conversion, empty history and no safety guarantees.
- **Owner decisions** — Review language and preferred report detail.
- **Status** — [Issue #6](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/6) · Draft on phase-13-reports, based on PR #14.

## Phase 14 · Local mobile dashboard

Make stored results readable on a phone-sized screen.

- **Dependency** — Phase 13 report data.
- **Requirements and acceptance** — Generate a responsive local HTML file with time, status, window details and uncertainty. Escape untrusted content. No server, remote assets or analytics.
- **Regression tests** — Markup injection, offline operation, narrow viewport, missing evidence and warning display.
- **Owner decisions** — Decide whether any future hosting or shared access is appropriate.
- **Status** — [Issue #7](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/7) · Draft on phase-14-dashboard, based on PR #15.

## Phase 15 · Simulated notification delivery

Exercise Telegram-style transitions locally without transport.

- **Dependency** — Phase 7 transition queue and Phase 13 formatting.
- **Requirements and acceptance** — Preview transitions offline. Suppress duplicates, expired and superseded entries. Never read credentials, send or mark previews delivered.
- **Regression tests** — Repeated runs, expiration, favorable loss, warning transitions, disabled network.
- **Owner decisions** — Review message wording, quiet hours and recipient policy separately before any live delivery.
- **Status** — [Issue #8](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/8) · Draft on phase-15-previews, based on PR #16.

## Phase 16 · Reliability and recovery testing

Verify repeatability through outages, restarts and repeated workloads.

- **Dependency** — Phases 10–15 integrated pipeline.
- **Requirements and acceptance** — Run offline fault and recovery cases plus a bounded workload. Confirm no overlapping polling, partial transactions or duplicated transitions. Document recovery steps and observed limits.
- **Regression tests** — Transient and persistent outage, lock contention, interrupted write, restart and repeated seven-day runs.
- **Owner decisions** — Set operating resource limits, retention and recovery objectives.
- **Status** — [Issue #9](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/9) · Draft on phase-16-recovery, based on PR #17.

## Phase 17 · Deployment preparation only

Prepare a reviewable operating and rollback plan.

- **Dependency** — Phase 16 recovery evidence.
- **Requirements and acceptance** — Provide a local preflight and runbook with release blockers, backup checks, rollback and stop criteria. Do not install services or deploy.
- **Regression tests** — Offline preflight, missing configuration, unavailable or incompatible history and blocked release.
- **Owner decisions** — Owner must separately approve hosting, costs, release, credentials, retention and any outbound delivery.
- **Status** — [Issue #10](https://github.com/Dylanthedo/Santa-cruz-swell-bot/issues/10) · Draft on phase-17-preflight, based on PR #18.
