"""Historical display only. Never recompute or override a stored decision."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from .config import Limits, Settings
from .evaluate import Result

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


def latest(db: sqlite3.Connection) -> Snapshot:
    run = db.execute(
        "SELECT id,location,at,settings,failures FROM runs ORDER BY at DESC,id DESC LIMIT 1"
    ).fetchone()
    if not run:
        return Snapshot("No archived runs.", (), ())
    run_id, location, stamp, settings, failures = run
    cfg = Settings.model_validate_json(settings)

    def local(t: datetime) -> str:
        return t.astimezone(cfg.timezone).strftime("%Y-%m-%d %H:%M %Z")

    import json

    checks = list(json.loads(failures))
    windows = []
    for (raw,) in db.execute(
        "SELECT details FROM results WHERE run_id=? ORDER BY start,end", (run_id,)
    ):
        result = Result.model_validate_json(raw)
        lines = list(result.reasons)
        lines.append(result.area_date_check or "Area target-date check not recorded")
        checks.extend(result.diagnostics)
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
    if not windows:
        checks.append("No stored window assessments.")
    return Snapshot(
        f"Run {run_id} · {local(datetime.fromisoformat(stamp))} · {location}",
        tuple(windows),
        tuple(dict.fromkeys(checks)),
    )
