# Santa Cruz SwellBot

SwellBot will monitor marine forecasts for rental skiff fishing near Santa Cruz Municipal Wharf. Phase 1 validates a YAML file and prints its local fishing windows. It does not fetch forecasts, evaluate conditions, store history or send alerts.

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

Windows use whole local hours and end on the same day, with 24 denoting midnight. Under `limits`, wind and gusts are maxima in knots, local significant wave height and wind chop are maxima in feet, and visibility is a minimum in nautical miles. Polling and freshness fields are validated for future use. The global 180-minute freshness limit is provisional. Provider-specific freshness rules will supplement or replace it. YAML keys must be unique within each mapping, and fishing windows must be distinct.

Keep secrets in an ignored local `.env` file. Phase 1 reads no environment credentials.

## Development checks

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

See [the proposed architecture](docs/DESIGN.md) and [project instructions](AGENTS.md).
