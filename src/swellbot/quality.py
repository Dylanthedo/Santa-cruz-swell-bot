"""Check interval coverage separately for each required quantity."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from .config import Limits, Settings
from .models import MarineForecast


def inspect_window(
    rows: Sequence[MarineForecast],
    start: datetime,
    end: datetime,
    now: datetime,
    settings: Settings,
    location: str | None = None,
) -> tuple[dict[str, MarineForecast], set[str], set[str]]:
    if any(t.tzinfo is None for t in (start, end, now)):
        raise ValueError("Aware times required")
    start, end, now = (t.astimezone(UTC) for t in (start, end, now))
    if end <= start:
        raise ValueError("Invalid bounds")
    issues = set()
    hazards = set()
    worst = {}
    if start < now:
        issues.add("window already started")
    spans = []
    for row in rows:
        a = max(start, row.valid_from.astimezone(UTC))
        b = min(end, row.valid_until.astimezone(UTC))
        if a >= b:
            continue
        if location is not None and row.location != location:
            issues.add("location mismatch")
            continue
        if row.product == "MOP forecast":
            issues.add("context only model")
            continue
        hazards.update(row.hazards or ())
        age = settings.max_age_minutes
        stamp = row.issued_at
        if row.source.startswith("NWS grid"):
            age = settings.grid_max_age_minutes or age
        elif row.source == "NWS alerts":
            stamp = row.retrieved_at
            age = settings.alert_snapshot_minutes
        if row.retrieved_at.astimezone(UTC) > now or now - stamp.astimezone(
            UTC
        ) > timedelta(minutes=age):
            issues.add("stale or future evidence")
        spans.append((a, b, row))
    cuts = sorted({start, end} | {t for a, b, _ in spans for t in (a, b)})
    for a, b in zip(cuts, cuts[1:], strict=False):
        active = [row for left, right, row in spans if left <= a and right >= b]
        for field in (*Limits.model_fields, "hazards"):
            values = [
                (getattr(row, field), row)
                for row in active
                if getattr(row, field) is not None
            ]
            if not values:
                issues.add("missing " + field)
                continue
            if len({value for value, _ in values}) > 1:
                issues.add("conflicting " + field)
            if field == "hazards":
                continue
            for value, row in values:
                if field not in worst or (
                    value < getattr(worst[field], field)
                    if field == "visibility_nm"
                    else value > getattr(worst[field], field)
                ):
                    worst[field] = row
    return worst, issues, hazards
