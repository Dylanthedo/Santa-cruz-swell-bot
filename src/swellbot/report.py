"""Historical display only. Never recompute or override a stored decision."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from .assessment import archived_assessment, check_window, strict_json
from .config import Limits, Settings
from .normalize import instant

LABELS = {
    "wind_knots": ("Wind", "kn"),
    "gust_knots": ("Gusts", "kn"),
    "wave_ft": ("Significant wave height", "ft"),
    "chop_ft": ("Wind chop", "ft"),
    "visibility_nm": ("Visibility", "nmi"),
}
NOTICE = "Archived snapshot only. Personal preferences cannot guarantee boating safety."


@dataclass(frozen=True)
class Snapshot:
    heading: str
    windows: tuple[tuple[str, str, tuple[str, ...]], ...]
    diagnostics: tuple[str, ...]

    def text(self) -> str:
        sections = [NOTICE, self.heading]
        for title, status, lines in self.windows:
            sections.append("\n".join([title + " | " + status, *lines]))
        if self.diagnostics:
            sections.append("Source checks\n" + "\n".join(self.diagnostics))
        return "\n\n".join(sections)


_INVALID = (
    TypeError,
    ValueError,
    KeyError,
    AttributeError,
    RecursionError,
    OverflowError,
)


def latest(db: sqlite3.Connection, *, strict: bool = False) -> Snapshot:
    try:
        # Compare instants, not differently offset timestamp strings. An
        # unreadable timestamp makes the identity of the newest run uncertain.
        newest = max(
            (
                (instant(stamp), key)
                for key, stamp in db.execute("SELECT id,at FROM runs")
            ),
            default=None,
        )
        if newest is None:
            return Snapshot("No archived runs.", (), ())
        completed, run_id = newest
        location, stamp, settings, failures = db.execute(
            "SELECT location,at,settings,failures FROM runs WHERE id=?", (run_id,)
        ).fetchone()
        if (
            not isinstance(location, str)
            or not location.strip()
            or instant(stamp) != completed
        ):
            raise ValueError
        cfg = Settings.model_validate(strict_json(settings))
        checks = strict_json(failures)
        if not isinstance(checks, list) or not all(
            isinstance(item, str) for item in checks
        ):
            raise ValueError
        poll_day = completed.astimezone(cfg.timezone).date()
    except _INVALID:
        raise ValueError("Unverifiable archive metadata") from None

    def local(t: datetime) -> str:
        return t.astimezone(cfg.timezone).strftime("%Y-%m-%d %H:%M %Z")

    windows = []
    suppressed = 0
    for fields in db.execute(
        "SELECT location,window,start,end,status,details FROM results WHERE run_id=? ORDER BY start,end",
        (run_id,),
    ):
        try:
            result = archived_assessment(location, stamp, *fields)
            check_window(result, cfg)
            lead = (result.start.astimezone(cfg.timezone).date() - poll_day).days
            if not 0 <= lead < cfg.forecast_days:
                raise ValueError
            lines = list(result.reasons)
            if result.grid_hazard_check:
                lines.append(result.grid_hazard_check)
            for field in Limits.model_fields:
                label, unit = LABELS[field]
                row = result.worst.get(field)
                if row is None or getattr(row, field) is None:
                    lines.append(f"{label} unavailable")
                    continue
                a = max(result.start, row.valid_from)
                b = min(result.end, row.valid_until)
                if a >= b or row.location not in (None, location):
                    raise ValueError
                lines.append(
                    f"{label} {getattr(row, field):.2f} {unit} · {local(a)} – {local(b)} · {row.source}"
                )
            for item in result.evidence:
                lines.append(
                    f"{local(item.start)} – {local(item.end)} · {item.finding} {' '.join(item.sources)}".strip()
                )
            windows.append(
                (
                    local(result.start) + " – " + local(result.end),
                    result.status.value,
                    tuple(lines),
                )
            )
            checks.extend(result.diagnostics)
        except _INVALID:
            if strict:
                raise ValueError("Invalid archive window") from None
            suppressed += 1
            continue
    if suppressed:
        checks.append(f"Unverified windows withheld: {suppressed}")
    elif not windows:
        checks.append("No stored window assessments.")
    return Snapshot(
        f"Run {run_id} · {local(completed)} · {location}",
        tuple(windows),
        tuple(dict.fromkeys(checks)),
    )
