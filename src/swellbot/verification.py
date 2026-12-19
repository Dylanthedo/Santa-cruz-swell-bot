"""Offline pairing only. Scores never enter fishing decisions."""

import json
import sqlite3
from bisect import bisect_left
from collections import defaultdict
from datetime import UTC, datetime
from statistics import fmean

from pydantic import BaseModel

from .models import MarineForecast
from .normalize import FIELDS, Observation, instant


class WavePair(BaseModel):
    forecast: MarineForecast
    observation: Observation
    lead_seconds: float
    error_ft: float


def wave_pair(forecast: MarineForecast, observation: Observation) -> WavePair | None:
    """One previously available prediction at the published Point Santa Cruz position."""
    at = observation.observed_at.astimezone(UTC)
    if (
        forecast.product != "grid"
        or forecast.source != "NWS grid"
        or forecast.location != "36.934,-122.034"
        or observation.source != "NDBC 46269"
        or forecast.wave_ft is None
        or observation.wave_ft is None
        or not forecast.valid_from.astimezone(UTC)
        <= at
        < forecast.valid_until.astimezone(UTC)
        or forecast.retrieved_at.astimezone(UTC) >= at
        or observation.retrieved_at.astimezone(UTC) < at
    ):
        return None
    return WavePair(
        forecast=forecast,
        observation=observation,
        lead_seconds=(at - forecast.issued_at.astimezone(UTC)).total_seconds(),
        error_ft=forecast.wave_ft - observation.wave_ft,
    )


def benchmark_geography(raw: str) -> bool:
    """Require affirmative stored discovery evidence, including for older archives."""
    from .geography import Point, discovery_error
    from .providers import NWS

    try:
        products = json.loads(raw)
        discovery = json.loads(products["point"], object_pairs_hook=_unique)
        props = discovery["properties"]
        grid = json.loads(products["grid"])["properties"]
        return (
            discovery_error(discovery, Point(latitude=36.934, longitude=-122.034))
            is None
            and props["forecastZone"] == NWS + "/zones/forecast/PZZ535"
            and props["forecastGridData"] == NWS + "/gridpoints/MTR/91,65"
            and type(grid["gridX"]) is int
            and type(grid["gridY"]) is int
            and (grid["gridId"], grid["gridX"], grid["gridY"]) == ("MTR", 91, 65)
        )
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return False


_AMBIGUOUS = object()


def _normalized(pairs: list[tuple[str, object]]) -> object:
    # Isolate duplicate fields to one object so sibling forecasts survive.
    try:
        return _unique(pairs)
    except ValueError:
        return _AMBIGUOUS


def _archive_list(raw: str) -> list:
    values = json.loads(raw, object_pairs_hook=_normalized)
    if not isinstance(values, list):
        raise ValueError
    return values


def _failures(raw: str) -> list[str]:
    names = _archive_list(raw)
    if not all(isinstance(name, str) for name in names):
        raise ValueError
    return names


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Ambiguous product metadata")
    return data


def _receipt_ok(
    completed: str, products: dict, product: str, receipt: datetime
) -> bool:
    try:
        if receipt.astimezone(UTC) > instant(completed):
            return False
        if "normalized_retrieved" not in products:
            return True
        stamps = json.loads(products["normalized_retrieved"], object_pairs_hook=_unique)
        return isinstance(stamps, dict) and (
            product not in stamps or instant(stamps[product]) == receipt.astimezone(UTC)
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        return False


def _grid_issue(products: dict) -> datetime | None:
    """Legacy grids may omit updateTime. Explicit null is not an omission."""
    props = json.loads(products["grid"], object_pairs_hook=_unique)["properties"]
    return instant(props["updateTime"]) if "updateTime" in props else None


def accuracy(db: sqlite3.Connection) -> str:
    """One error per observation and forecast issuance. Omit conflicting repeats."""
    observations: dict[datetime, Observation] = {}
    conflicts = set()
    missing = rejected = bad_geo = invalid_source = late = unaligned = 0
    malformed_runs: set[int] = set()
    bad_forecasts = bad_observations = 0
    excluded = legacy = confirmed = 0
    wave_name = "waveHeight"
    _, wave_unit, _ = FIELDS[wave_name]
    forecast_keys = set()
    for run_id, completed, raw, failures in db.execute(
        "SELECT id,at,products,failures FROM runs WHERE location=?",
        ("36.934,-122.034",),
    ):
        try:
            data = json.loads(raw, object_pairs_hook=_unique)
            if not isinstance(data, dict):
                raise ValueError
            names = _failures(failures)
        except (ValueError, TypeError, RecursionError):
            malformed_runs.add(run_id)
            continue
        if any(f.startswith("point_buoy") for f in names):
            rejected += 1
            continue
        if "normalized_point_buoy" not in data:
            missing += 1
            continue
        try:
            normalized = json.loads(
                data["normalized_point_buoy"], object_pairs_hook=_normalized
            )
            if normalized is _AMBIGUOUS:
                bad_observations += 1
                continue
            obs = Observation.model_validate(normalized)
        except (ValueError, TypeError, RecursionError):
            rejected += 1
            continue
        if (
            obs.source != "NDBC 46269"
            or obs.wave_ft is None
            or obs.retrieved_at < obs.observed_at
        ):
            rejected += 1
            continue
        if not _receipt_ok(completed, data, "point_buoy", obs.retrieved_at):
            bad_observations += 1
            continue
        at = obs.observed_at.astimezone(UTC)
        if observations.setdefault(at, obs).wave_ft != obs.wave_ft:
            conflicts.add(at)
    times = sorted(observations.keys() - conflicts)
    pairs: dict[tuple[datetime, datetime], set[float]] = defaultdict(set)
    for run_id, completed, raw, failures, products in db.execute(
        "SELECT id,at,records,failures,products FROM runs WHERE location=?",
        ("36.934,-122.034",),
    ):
        if run_id in malformed_runs:
            continue
        try:
            data = json.loads(products, object_pairs_hook=_unique)
            records = _archive_list(raw)
            names = _failures(failures)
        except (ValueError, TypeError, RecursionError):
            malformed_runs.add(run_id)
            continue
        verified = benchmark_geography(products) and not any(
            f.startswith(("grid", "unverified marine zone", "point geometry"))
            for f in names
        )
        issue = None
        invalid_issue = False
        if verified:
            try:
                issue = _grid_issue(data)
            except (TypeError, KeyError, ValueError, OverflowError, RecursionError):
                invalid_issue = True
        for record in records:
            if record is _AMBIGUOUS:
                bad_forecasts += 1
                continue
            if not isinstance(record, dict):
                invalid_source += 1
                continue
            if record.get("wave_ft") is None:
                continue
            if not verified:
                bad_geo += 1
                continue
            try:
                row = MarineForecast.model_validate(record)
            except ValueError:
                invalid_source += 1
                continue
            if row.location != "36.934,-122.034":
                bad_geo += 1
                continue
            if row.product != "grid" or row.source != "NWS grid":
                invalid_source += 1
                continue
            if not _receipt_ok(completed, data, "grid", row.retrieved_at):
                bad_forecasts += 1
                continue
            if (
                invalid_issue
                or (issue is not None and issue != row.issued_at.astimezone(UTC))
                or row.native_field not in (None, wave_name)
                or row.native_unit not in (None, wave_unit)
            ):
                excluded += 1
                continue
            if issue is None or row.native_field is None or row.native_unit is None:
                legacy += 1
            else:
                confirmed += 1
            forecast_keys.add((row.issued_at, row.valid_from, row.valid_until))
            candidates = times[
                bisect_left(times, row.valid_from) : bisect_left(times, row.valid_until)
            ]
            if not candidates:
                unaligned += 1
            for at in candidates:
                pair = wave_pair(row, observations[at])
                if pair:
                    pairs[at, row.issued_at].add(pair.error_ft)
                else:
                    late += 1
    groups: dict[int, list[float]] = defaultdict(list)
    for (at, issued), values in pairs.items():
        if len(values) == 1:
            groups[(at - issued).days].append(next(iter(values)))
    matched = sum(map(len, groups.values()))
    lines = [
        f"Eligible observations={len(times)} | eligible forecast intervals={len(forecast_keys)} | matched pairs={matched}",
        f"Station runs missing={missing} | rejected={rejected} | conflicting observation times={len(conflicts)}",
        f"Forecast records excluded for geography/grid={bad_geo} | invalid source or record={invalid_source} | no aligned observation={unaligned}",
        f"Receipt exclusions | forecasts={bad_forecasts} observations={bad_observations}",
        f"Provenance records | excluded={excluded} legacy={legacy} verified={confirmed}",
        f"Malformed archive runs={len(malformed_runs)}",
        f"Late retrieval attempts={late} | conflicting forecast pairs={len(pairs) - matched}",
    ]
    if not groups:
        return "\n".join(["Insufficient evidence for matched wave errors.", *lines])
    lines.append("Experimental wave errors in feet | NWS minus NDBC 46269")
    for day, errors in sorted(groups.items()):
        lines.append(
            f"{24 * day}–{24 * (day + 1)} h | n={len(errors)} | bias {fmean(errors):+.2f} | MAE {fmean(map(abs, errors)):.2f}"
        )
    return "\n".join(lines)
