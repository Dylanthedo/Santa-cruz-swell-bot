# Santa Cruz SwellBot design

## Scope and boundaries

Phase 1 provides the composition point in `__main__.py`, immutable YAML settings in `config.py`, and normalized forecast and status contracts in `models.py`. The CLI defaults to offline validation. Phases 2–8 implement the pipeline below with the restrictions in [the development report](OVERNIGHT_REPORT.md). Delivery remains a design proposal.

A scheduled run will capture one aware reference time and one settings snapshot, collect evidence, evaluate each local window, persist results and queue any notifications. Network and database operations stay outside deterministic rules. No AI inference is required.

## Pipeline

1. **Providers** will use HTTPX with explicit timeouts, bounded retries for transient failures and provider-specific request limits. Verify coverage, geography and product semantics before selecting NOAA/NWS forecasts and alerts, NDBC and CDIP observations or NOAA tides. Record failures per product so one outage does not erase other evidence. Never substitute offshore measurements for verified local forecasts.
2. **Normalization** will map each product independently. Retain source and product identity, original timestamps and units for audit. MarineForecast represents a single source interval with issue and retrieval times. Convert sustained wind and gusts to knots, local significant wave height and wind chop to feet, and visibility to nautical miles. Keep chop separate from total waves. Model observations and tide predictions separately when their schemas are verified.
3. **Quality** will validate units, source relevance, interval coverage and freshness for every required field. Compare issue time to run time, never refresh an old forecast by downloading it again. Verify product-specific age limits before deployment. The example 180 minutes is a placeholder. Flag invalid records, unresolved disagreements and gaps. Do not interpolate gaps, average conflicting sources or extend short forecasts. A missing hazard feed differs from a successful check reporting no hazards.
4. **Hazards** will check verified significant marine hazards overlapping the area and time window. Preserve supporting source, applicability and validity. Evaluate confirmed hazards even when other inputs fail quality checks. Define significant products and geographic matching before enabling this layer.
5. **Evaluation** will consume quality findings, hazard findings and normalized intervals without I/O. Return a status, reasons, worst values with their times and supporting sources for each independent window.
6. **History** will use SQLite transactions with versioned schema migrations. Store runs, settings snapshots, source records, quality findings and evaluations keyed by run and window. Index by location and UTC bounds for comparison across runs. Persist pending notification events with the evaluation in one transaction.
7. **Notifications** will compare the same location and window across runs. Queue Telegram notices on entry into FAVORABLE and warnings on departure from FAVORABLE. Distinguish lost evidence from observed deterioration. Suppress unchanged statuses, deduplicate by transition and retry failed delivery with bounded backoff. Keep tokens in environment variables and redact them from logs.
8. **Scheduling** will invoke a single-run service every configured interval, initially 30 minutes. Prevent overlapping runs, record failures and recompute calendar windows after restarts. Inject clock and provider inputs for offline tests.

## Time and decision rules

Construct each day's two local half-open intervals independently over seven local calendar dates. Resolve boundaries through America/Los_Angeles zone rules and compare instants in UTC. Avoid fixed 24-hour increments across daylight saving changes. Flag ambiguous or nonexistent custom boundaries as UNKNOWN until resolved. Include every overlapping interval, exclude intervals starting at the end and require complete coverage. A partially elapsed window cannot qualify using remaining hours alone.

Apply the first matching rule.

| Status | Condition |
| --- | --- |
| BLOCKED | A confirmed significant hazard applies to any part of the window. |
| UNKNOWN | Critical evidence is missing, invalid, stale or conflicting, including incomplete hazard coverage. |
| NOT_IDEAL | Any maximum exceeds its configured limit or minimum visibility falls below its limit. |
| FAVORABLE | Complete, current and consistent evidence meets every preference with no significant hazard. |

Use maxima for sustained wind, gusts, significant wave height and chop, and minimum visibility. Equality meets a preference. Retain known breaches even when a higher priority status applies. Conditions after noon can affect the longer window alone. No status guarantees boating safety.

## Verification before live use

Confirm the fishing area, provider products, update cadence, source conflict tolerances and hazard mapping. Test gaps, stale and contradictory sources, threshold equality, late deterioration, DST changes, hazard precedence, restart recovery and duplicate delivery suppression using offline fixtures. Keep live integrations disabled until approved.

## Phase 9 evidence policy

See [validation report](VALIDATION_REPORT.md) for geography, per-product age settings, CAP lifecycle and comparability. Each product carries its own receipt time. Query PZZ535 only after point discovery. Decode measurement layers independently. Keep CDIP model cells, NDBC observations and tides out of the NWS evaluator. Empty hazard intervals and successful active checks are diagnostic only. Persist the same window-specific gate reasons and preference breaches shown by the CLI. Offline wave pairs never affect decisions.
