# Santa Cruz SwellBot

SwellBot will monitor marine forecasts for rental skiff fishing near Santa Cruz Municipal Wharf. The default command validates YAML offline. Opt-in monitoring reads public products and saves local SQLite history. Delivery is disabled.

**These are personal calm-water preferences. They cannot guarantee safe boating.**

## Install and run

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository root on macOS, Windows or Linux.

```sh
uv python install 3.12
uv sync --locked
uv run swellbot --config config.example.yaml
```

The example prints a seven-day horizon and the windows 06:00–12:00 and 06:00–15:00 in America/Los_Angeles. No credentials or external data are needed to validate configuration.

For local preferences, copy `config.example.yaml` to `config.yaml` with `cp config.example.yaml config.yaml` on macOS or Linux, or `Copy-Item config.example.yaml config.yaml` in PowerShell. Edit the copy and run `uv run swellbot`. The equivalent module command is `uv run python -m swellbot`. A missing or invalid configuration exits with code 2.

Windows use whole local hours and end on the same day, with 24 denoting midnight. Under `limits`, wind and gusts are maxima in knots, local significant wave height and wind chop are maxima in feet, and visibility is a minimum in nautical miles. The global 180-minute freshness limit is provisional. Provider-specific freshness rules will supplement or replace it. YAML keys must be unique within each mapping, and fishing windows must be distinct.

Keep secrets in an ignored local `.env` file. No credentials are required.

## Experimental read-only monitoring

Supply an independently verified point as decimal latitude and longitude. No fishing point is bundled. The point is sent to NWS and saved locally. Replace LAT and LON before use.

```sh
uv run swellbot --config config.example.yaml --once --point LAT LON
```

Use `--watch` instead of `--once` for foreground polling. Stop with Ctrl+C. Missed intervals are skipped. Monitors using the same local database share an exclusive lock. Use a dedicated database via `--database` or the default `swellbot.sqlite3`. The database includes source snapshots, normalized context, results and local previews. No history pruning or outbound sender runs.

**Live results are restricted to UNKNOWN and BLOCKED.** Active alerts cannot clear future hours. See [the validation report](docs/VALIDATION_REPORT.md) for validation gaps. The pure evaluator can exercise all four statuses with complete evidence. The console prints reasons and SQLite stores worst values and source intervals. Buoys and tides supply context only.

## Development checks

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

See [the proposed architecture](docs/DESIGN.md) and [project instructions](AGENTS.md).

## Phase 9 validation

Read-only monitoring also checks the discovered Monterey Bay zone, Point Santa Cruz buoy availability and direct CDIP SC150 model cells. These research locations do not define the rental area. Product diagnostics separate stale or missing evidence from a successful active-alert check. Per-window grid checks do not clear future hazards. Review [source ages, time bounds and outstanding decisions](docs/VALIDATION_REPORT.md) before interpreting the results.

Run `uv run python -m swellbot.archive accuracy --database swellbot.sqlite3` to read historical wave errors without network access. Each issue time and observation time counts once. Conflicting repeats are excluded. Lead groups are half-open 24-hour intervals. Sample counts describe matched forecasts, not independent trials or calibrated safety probabilities.

Use `uv run python -m swellbot.archive report --database swellbot.sqlite3` for the most recent archived run across locations. It shows the selected point, local run timestamp, independent windows, recorded reasons, missing evidence and worst source intervals. Display values are rounded after evaluation. Treat the output as private historical information.

Generate the local dashboard with `uv run python -m swellbot.archive dashboard --database swellbot.sqlite3 --output swellbot.local.html`. Open the file locally. No server or browser scripts are required. It contains private location and timestamp data. Use a new filename ending in .local.html for each export. Existing files are never replaced. The snapshot does not refresh itself.

Run `uv run python -m swellbot.archive simulate --database swellbot.sqlite3` to inspect local Telegram-style previews. Each invocation reads the newest run per location. Only new transitions younger than one polling interval and before the window starts are shown. Re-reading can display the same preview. Nothing is transmitted, acknowledged or marked delivered. With the live gate intact, an empty preview is expected.

See the [roadmap](docs/ROADMAP.md), [geographic evidence](docs/GEOGRAPHY.md), [recovery drills](docs/RECOVERY.md) and [offline preflight](docs/PREFLIGHT.md). Release remains blocked.

### Buoy observation alignment

The parser checks the UTC time, direction, wind, gust and wave columns and units against the [NDBC standard meteorological format](https://www.ndbc.noaa.gov/faq/measdes.shtml). The first observation must have the same number of fields as the header and units. Additional aligned trailing columns are ignored. MM denotes a missing measurement. A rejected station contributes no normalized observation to new pairs. The archive is unchanged. Equal-width substitutions or compensating omissions and insertions can escape structural checks. A row alone cannot verify station identity.

Wave accuracy counts receipt exclusions per otherwise eligible forecast record and station observation before deduplication. Each needs an aware parent completion time at or after retrieval. If the optional normalized receipt map includes the corresponding grid or point_buoy entry, it must match the normalized retrieval instant. Legacy archives without the map or corresponding entry rely on the normalized receipt alone, still checked against completion. Malformed maps cannot verify timing. Forecast retrieval must precede observation, even when the poll completes later. No receipt is inferred from completion.

The archived wave benchmark counts provenance per forecast record after geography, source and receipt checks, before deduplication. Verified means the archived grid update time matches the normalized issue instant and the native wave field and unit match the normalization mapping. Compatible omissions of the issue metadata or native labels count as legacy. Malformed or contradictory issue metadata, ambiguous grid JSON and explicit label conflicts are excluded. These checks do not verify actual forecast skill or influence fishing assessments.
