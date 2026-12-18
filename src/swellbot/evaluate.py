"""Pure calendar and worst-condition decisions."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from pydantic import AwareDatetime, BaseModel

from .config import Settings
from .models import MarineForecast, Status
from .quality import EvidenceInterval, inspect_window


class Result(BaseModel):
    window: str
    start: AwareDatetime
    end: AwareDatetime
    status: Status
    reasons: tuple[str, ...]
    area_date_check: str | None = None
    grid_hazard_check: str | None = None
    evidence: tuple[EvidenceInterval, ...] = ()
    diagnostics: tuple[str, ...] = ()
    worst: dict[str, MarineForecast]


def boundary(day: date, hour: int, cfg: Settings) -> tuple[datetime, bool]:
    wall = datetime.combine(day, time()) + timedelta(hours=hour)
    local = wall.replace(tzinfo=cfg.timezone)
    return local.astimezone(UTC), local.utcoffset() != local.replace(fold=1).utcoffset()


def evaluate(
    rows: Sequence[MarineForecast],
    now: datetime,
    cfg: Settings,
    failures: Sequence[str] = (),
    *,
    location: str | None = None,
) -> list[Result]:
    if now.tzinfo is None:
        raise ValueError("Aware reference time required")
    today = now.astimezone(cfg.timezone).date()
    results = []
    for offset in range(cfg.forecast_days):
        day = today + timedelta(days=offset)
        for window in cfg.windows:
            start, left = boundary(day, window.start, cfg)
            end, right = boundary(day, window.end, cfg)
            issues = set(failures)
            worst = {}
            hazards = set()
            details: list[EvidenceInterval] = []
            if left or right:
                issues.add("ambiguous or nonexistent local boundary")
            if start < end:
                worst, missing, hazards = inspect_window(
                    rows, start, end, now, cfg, location, details
                )
                issues.update(missing)
            else:
                issues.add("invalid elapsed duration")
            breaches = set()
            for key, row in worst.items():
                value, limit = getattr(row, key), getattr(cfg.limits, key)
                if value < limit if key == "visibility_nm" else value > limit:
                    breaches.add("outside preference " + key)
            if hazards:
                status = Status.BLOCKED
            elif issues:
                status = Status.UNKNOWN
            elif breaches:
                status = Status.NOT_IDEAL
            else:
                status = Status.FAVORABLE
            results.append(
                Result(
                    window=f"{cfg.timezone} {day} {window.start:02}-{window.end:02}",
                    start=start,
                    end=end,
                    status=status,
                    reasons=tuple(sorted(issues | hazards | breaches)),
                    worst=worst,
                    evidence=tuple(details),
                )
            )
    return results
