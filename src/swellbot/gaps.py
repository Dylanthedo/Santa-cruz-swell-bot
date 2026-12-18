"""Read-only counts of archived interval findings, never a new assessment."""

import json
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .config import Limits
from .evaluate import Result
from .models import Status
from .normalize import FIELDS, instant

PACIFIC = ZoneInfo("America/Los_Angeles")


@dataclass
class _Group:
    dates: set[date] = field(default_factory=set)
    polls: int = 0
    blocked: int = 0
    unresolved: int = 0
    gaps: Counter[str] = field(default_factory=Counter)


def _findings(result: Result) -> set[str]:
    categories = set()
    for interval in result.evidence:
        finding = interval.finding
        if finding.startswith("stale or future "):
            name = finding.removeprefix("stale or future ")
            if name in FIELDS:
                name = FIELDS[name][0]
            elif name.startswith(("alerts", "zone_alerts")) or name == "grid hazards":
                name = "hazards"
            elif name not in Limits.model_fields and name != "hazards":
                name = "unspecified"
            categories.add("stale/future " + name)
        else:
            reason, _, name = finding.partition(" ")
            if reason in {"missing", "conflicting"} and name in (
                *Limits.model_fields,
                "hazards",
            ):
                categories.add(finding)
    return categories


def gap_report(db: sqlite3.Connection, location: str, first: date, last: date) -> str:
    """Sample every poll for the selected Pacific target dates, inclusive."""
    if not location.strip() or first > last or last == date.max:
        raise ValueError("Invalid location or date range")
    groups: dict[tuple[int, str, str], _Group] = defaultdict(_Group)
    rows = db.execute(
        """
        SELECT r.at,w.start,w.end,w.status,w.details
        FROM runs r JOIN results w ON w.run_id=r.id AND w.location=r.location
        WHERE r.location=? AND julianday(w.start)>=julianday(?)
        AND julianday(w.start)<julianday(?)
        """,
        (
            location,
            datetime.combine(first, time(), PACIFIC).isoformat(),
            datetime.combine(last + timedelta(days=1), time(), PACIFIC).isoformat(),
        ),
    )
    for stamp, start, end, status, raw in rows:
        at = instant(stamp)
        a, b = instant(start).astimezone(PACIFIC), instant(end).astimezone(PACIFIC)
        if (
            a.date() != b.date()
            or a.time() != time(6)
            or b.time() not in (time(12), time(15))
        ):
            continue
        details = json.loads(raw)
        if not isinstance(details, dict):
            raise ValueError("Invalid archived assessment")
        status = Status(status)
        lead = (a.date() - at.astimezone(PACIFIC).date()).days
        period = "elapsed" if at > a else "prospective"
        legacy = details.get("evidence") is None
        if legacy:
            period += " unassessable"
        group = groups[lead, f"06–{b.hour}", period]
        group.dates.add(a.date())
        group.polls += 1
        group.blocked += status == Status.BLOCKED
        if legacy:
            continue
        result = Result.model_validate(details)
        if (result.start, result.end, result.status) != (a, b, status):
            raise ValueError("Inconsistent archived assessment")
        gaps = _findings(result)
        group.gaps.update(gaps)
        if (
            any(g.endswith(" hazards") for g in gaps)
            or result.grid_hazard_check == "grid hazard coverage incomplete"
            or any(
                r.startswith(
                    (
                        "future hazard coverage unverified",
                        "unavailable alerts",
                        "unavailable zone_alerts",
                        "unavailable grid",
                        "unavailable unverified marine zone",
                    )
                )
                for r in result.reasons
            )
        ):
            group.unresolved += 1
    lines = [
        "Pacific target dates | recorded gaps only | absence of gaps never establishes clearance"
    ]
    for (lead, window, period), group in sorted(groups.items()):
        line = f"lead={lead} {window} {period} | polls={group.polls} dates={len(group.dates)} BLOCKED={group.blocked}"
        if not period.endswith("unassessable"):
            line += f" unresolved hazards={group.unresolved}"
            for finding, count in sorted(group.gaps.items()):
                line += f" | {finding}={count}"
        lines.append(line)
    if not groups:
        lines.append("No matching assessments.")
    return "\n".join(lines)
