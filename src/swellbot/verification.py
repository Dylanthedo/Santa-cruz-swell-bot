"""Offline pairing only. Scores never enter fishing decisions."""

import json
import sqlite3
from bisect import bisect_left
from collections import defaultdict
from datetime import UTC, datetime
from statistics import fmean

from pydantic import BaseModel

from .models import MarineForecast
from .normalize import Observation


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


def accuracy(db: sqlite3.Connection) -> str:
    """One error per observation and forecast issuance. Omit conflicting repeats."""
    observations: dict[datetime, Observation] = {}
    conflicts = set()
    for raw, failures in db.execute(
        "SELECT products,failures FROM runs WHERE location=?", ("36.934,-122.034",)
    ):
        data = json.loads(raw)
        if "normalized_point_buoy" not in data or any(
            f.startswith("point_buoy") for f in json.loads(failures)
        ):
            continue
        obs = Observation.model_validate_json(data["normalized_point_buoy"])
        if obs.source != "NDBC 46269" or obs.wave_ft is None:
            continue
        at = obs.observed_at.astimezone(UTC)
        if observations.setdefault(at, obs).wave_ft != obs.wave_ft:
            conflicts.add(at)
    times = sorted(observations.keys() - conflicts)
    pairs: dict[tuple[datetime, datetime], set[float]] = defaultdict(set)
    for raw, failures in db.execute(
        "SELECT records,failures FROM runs WHERE location=?", ("36.934,-122.034",)
    ):
        if any(f.startswith("grid") for f in json.loads(failures)):
            continue
        for record in json.loads(raw):
            if record.get("wave_ft") is None:
                continue
            row = MarineForecast.model_validate(record)
            for at in times[
                bisect_left(times, row.valid_from) : bisect_left(times, row.valid_until)
            ]:
                pair = wave_pair(row, observations[at])
                if pair:
                    pairs[at, row.issued_at].add(pair.error_ft)
    groups: dict[int, list[float]] = defaultdict(list)
    for (at, issued), values in pairs.items():
        if len(values) == 1:
            groups[(at - issued).days].append(next(iter(values)))
    if not groups:
        return "Insufficient evidence for matched wave errors."
    lines = ["Experimental wave errors in feet | NWS minus NDBC 46269"]
    for day, errors in sorted(groups.items()):
        lines.append(
            f"{24 * day}–{24 * (day + 1)} h | n={len(errors)} | bias {fmean(errors):+.2f} | MAE {fmean(map(abs, errors)):.2f}"
        )
    return "\n".join(lines)
