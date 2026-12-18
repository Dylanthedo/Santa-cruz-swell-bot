"""Local previews only. No credentials, transport or background sender."""

import sqlite3
from datetime import UTC, datetime, timedelta

from .config import Settings
from .evaluate import Result
from .models import Status
from .normalize import instant


def preview(previous: Status | None, result: Result) -> str | None:
    current = result.status
    if previous == current or Status.FAVORABLE not in (previous, current):
        return None
    summary = {
        Status.FAVORABLE: "Personal preferences met",
        Status.UNKNOWN: "Evidence incomplete or window underway",
        Status.NOT_IDEAL: "Conditions exceed preferences",
        Status.BLOCKED: "Marine hazard detected",
    }[current]
    return f"{result.window} | {current.value} | {summary}. No guarantee of boating safety."


def simulate(db: sqlite3.Connection, now: datetime) -> tuple[str, ...]:
    """Read only fresh transitions emitted by the latest run at each location."""
    if now.tzinfo is None:
        raise ValueError("Aware simulation time required")
    now = now.astimezone(UTC)
    previews = []
    query = """
        SELECT o.run_id,r.location,r.at,r.settings,s.details,o.body
        FROM outbox o JOIN runs r ON r.id=o.run_id
        JOIN results s ON s.run_id=o.run_id AND s.window=o.window
        WHERE r.id=(SELECT max(id) FROM runs WHERE location=r.location)
        ORDER BY r.id,s.start,s.end
    """
    for run_id, location, stamp, settings, details, body in db.execute(query):
        cfg = Settings.model_validate_json(settings)
        age = now - instant(stamp)
        result = Result.model_validate_json(details)
        if (
            not timedelta() <= age < timedelta(minutes=cfg.poll_minutes)
            or result.start <= now
        ):
            continue
        previews.append(f"[SIMULATION ONLY · {run_id} · {location}] {body}")
    return tuple(previews)
