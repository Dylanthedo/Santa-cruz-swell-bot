"""Local previews only. No credentials, transport or background sender."""

import sqlite3
from datetime import UTC, datetime, timedelta

from .assessment import archived_assessment, strict_json
from .config import Settings
from .evaluate import Result, boundary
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


def _prior(
    db: sqlite3.Connection, run_id: int, location: str, result: Result, stamp: str
) -> Status | None:
    # Match save() ordering. Check both location columns so a crossed key
    # cannot disguise a corrupt predecessor as a first entry.
    row = db.execute(
        """
        SELECT r.location,r.at,s.location,s.window,s.start,s.end,s.status,s.details
        FROM results s LEFT JOIN runs r ON r.id=s.run_id
        WHERE s.run_id < ? AND s.window=? AND (r.location=? OR s.location=?)
        ORDER BY s.run_id DESC LIMIT 1
    """,
        (run_id, result.window, location, location),
    ).fetchone()
    if row is None:
        return None
    prior = archived_assessment(*row)
    if (prior.start, prior.end) != (result.start, result.end):
        raise ValueError("Inconsistent transition window")
    if instant(row[1]) >= instant(stamp):
        raise ValueError("Inconsistent transition order")
    return prior.status


def _check_window(result: Result, cfg: Settings) -> None:
    day = result.start.astimezone(cfg.timezone).date()
    for window in cfg.windows:
        label = f"{cfg.timezone} {day} {window.start:02}-{window.end:02}"
        if (
            result.window == label
            and result.start == boundary(day, window.start, cfg)[0]
            and result.end == boundary(day, window.end, cfg)[0]
        ):
            return
    raise ValueError("Unverified window")


def simulate(db: sqlite3.Connection, now: datetime) -> tuple[str, ...]:
    """Render only verified fresh transitions. Never echo stored message text."""
    if now.tzinfo is None:
        raise ValueError("Aware simulation time required")
    now = now.astimezone(UTC)
    previews = []
    suppressed = 0
    query = """
        SELECT o.run_id,r.settings,o.body,r.location,r.at,
               s.location,s.window,s.start,s.end,s.status,s.details
        FROM outbox o LEFT JOIN runs r ON r.id=o.run_id
        LEFT JOIN results s ON s.run_id=o.run_id AND s.window=o.window
        WHERE r.id IS NULL OR r.location IS NULL OR
              r.id=(SELECT max(id) FROM runs WHERE location=r.location)
        ORDER BY r.id,s.start,s.end
    """
    for run_id, settings, body, location, stamp, *fields in db.execute(query):
        try:
            cfg = Settings.model_validate(strict_json(settings))
            age = now - instant(stamp)
            if not timedelta() <= age < timedelta(minutes=cfg.poll_minutes):
                continue
            result = archived_assessment(location, stamp, *fields)
            if result.start <= now:
                continue
            _check_window(result, cfg)
            previous = _prior(db, run_id, location, result, stamp)
            expected = preview(previous, result)
            if expected is None or expected != body:
                raise ValueError("Unverified preview")
        except (
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            RecursionError,
            AttributeError,
        ):
            suppressed += 1
            continue
        previews.append(f"[SIMULATION ONLY · run {run_id}] {expected}")
    if suppressed:
        previews.append(
            f"[SIMULATION ONLY] Unverified previews suppressed: {suppressed}"
        )
    return tuple(previews)
