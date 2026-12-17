# Santa Cruz SwellBot overnight development report

17 December 2026 · local branch `develop` · base `8d185fd`

## Decision for review

**Keep the bot experimental.** The point-specific monitoring path can report BLOCKED or UNKNOWN. It cannot certify complete future hazard coverage, so it cannot announce a favorable window. Preference breaches remain visible in reasons. No assessment guarantees boating safety.

The workspace contained DESIGN.md and the Phase 1 checkpoint, with no separate overnight specification. I used the documented pipeline and the authorization for autonomous phases 2–8. The work covers a local, read-only monitor, independent evaluator, SQLite history and an unsent transition queue. It does not provide production notification delivery. The [progress log](PROGRESS.md) records each checkpoint.

## Local checkpoints and tests

Each checkpoint passed the entire offline suite then available, Ruff lint and Ruff formatting. Counts are cumulative.

| Phase | Commit | Tests | Work |
|---|---|---:|---|
| 2 | a7e9602 | 43 | HTTPX readers, point discovery, host restriction, explicit timeout, one retry for selected transient failures and isolated product errors |
| 3 | effb484 | 50 | UTC forecast intervals, unit conversions, separate observation and tide models, missing value preservation |
| 4 | cdd4e6b | 53 | Critical field coverage over every subinterval, conflict and age checks, positive NWS alerts |
| 5 | f70ebdc | 61 | Seven local dates, independent 06–12 and 06–15 windows, worst values, source intervals, reasons and status precedence |
| 6 | a24361e | 62 | SQLite schema v1, transaction rollback, restart persistence, rejection of duplicate or earlier runs |
| 7 | 81b5417 | 63 | Local previews for entry into and departure from FAVORABLE, atomic with the assessment, repeated statuses suppressed |
| 8 | 959c1d1 | 68 | Opt-in CLI, one-shot execution, foreground polling, SQLite overlap guard and simulated outages |
| Review | 0d36377 | 69 | Independently decode selected grid warnings even if alert requests or measurement parsing fail |

Final verification on macOS with Python 3.12.16 used `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .`. All 41 Phase 1 tests remain, with 28 additional cases. Test inputs are offline boundary and parser fixtures. No generated conditions were presented as observations. The CLI validation and help commands also ran successfully. No new dependencies.

## Public API verification

Read-only probes used the published offshore [NDBC 46236 station](https://www.ndbc.noaa.gov/station_page.php?station=46236) for NWS schema discovery. This point is not a Santa Cruz Wharf fishing location. No operational coordinates were inferred or saved as defaults.

| Product | Observed during this run | Boundary |
|---|---|---|
| [NWS web service](https://www.weather.gov/documentation/services-web-api) | Point discovery returned forecastGridData. Grid returned wind and gusts in km/h, visibility and both wave layers in metres. Point alerts returned a FeatureCollection. | Response shapes verified at one offshore point. Changed units, missing layers and nulls cannot establish coverage. |
| [NWS hazard codes](https://www.weather.gov/media/vtec/VTEC_explanation_ver9.pdf) | Follow-up grid probe returned an empty hazard array within a timed interval. Positive SC.Y, GL.W and SR.W mappings are implemented. | Positive grid detection checked with a controlled advisory test. A live positive warning was not verified. Event list is partial. |
| [NDBC 46042](https://www.ndbc.noaa.gov/station_page.php?station=46042) and [Scripps 46236](https://www.ndbc.noaa.gov/station_page.php?station=46236) | Both realtime2 text feeds returned headers and a parseable observation. | Offshore context only. Scripps/CDIP 156 via NDBC, no direct CDIP API verification. |
| [Santa Cruz CO-OPS 9413745](https://tidesandcurrents.noaa.gov/noaatidepredictions.html?id=9413745) | [CO-OPS API](https://api.tidesandcurrents.noaa.gov/api/prod/) returned high and low tide predictions in GMT and feet relative to MLLW. | Predictions only. No interpolation or tide-based rating. |

One integrated HTTPX run against a temporary SQLite database before the secondary hazard check returned all six products, parsed 172 forecast records, stored 14 UNKNOWN results and created zero outbox entries. No product failures were recorded. The database was temporary. This check verifies interoperability only. The final secondary check was tested offline. No real notifications, services, deployments, merges or pushes were activated.

## Operation and safeguards

Default CLI validation remains offline. See [README](../README.md) for the opt-in --once and --watch commands. No monitor was left running. The foreground loop polls on the configured interval, skips missed ticks and uses a database-specific lock. A failed product can be recorded without discarding other products. Storage errors stop the loop. Runs persist settings, source snapshots, normalized rows, failures, and results. Buoy history is trimmed to headers and the latest source row. The run completion timestamp represents retrieval for the batch.

The evaluator compares UTC instants inside half-open local windows. Equality meets a preference. It uses maximum wind, gusts, wave and chop and minimum visibility. Any overlapping confirmed hazard takes precedence over insufficient data, then preference breaches, then favorable classification. Missing coverage, differing concurrent values, late starts, ambiguous boundaries and stale inputs prevent favorable classification. Missing hazard evidence is distinct from an explicit empty assessment. Observations and tides never fill gaps in the forecast.

## Remaining work before operational use

1. Validate the fishing area, marine zone and nearshore representativeness with the owner. Verify wind-wave height as a chop proxy and grid interval semantics. A grid forecast cannot establish the actual worst instant within an interval.
2. Establish full future hazard coverage rules, complete alert and grid event mappings, verify marine geography and handle pagination and alert lifecycle. The current positive-only policy intentionally leaves other live results UNKNOWN. All four statuses are available in the pure evaluator.
3. Replace or supplement the provisional global 180-minute rule with product-specific age limits. Review strict conflict handling, per-product retrieval timestamps, request limits, backoff and source changes. Add live schema monitoring only with approval.
4. Review timestamp and location privacy, database growth, pruning, backup and migration policy. History has no retention cap. Run longer outage and restart trials, plus Windows and Linux verification. Only simulated polling was exercised.
5. Keep outbound delivery disabled. Before separately authorized Telegram work, define expiry, retry, idempotency and recipient controls. Never replay stale local previews as live recommendations.
