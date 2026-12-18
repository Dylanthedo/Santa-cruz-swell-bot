from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.config import Settings, Window
from swellbot.evaluate import evaluate
from swellbot.models import MarineForecast, Status

CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
NOW = datetime(2026, 1, 1, 13, tzinfo=UTC)
NOON = NOW + timedelta(hours=7)
ROW = MarineForecast(
    source="test limits",
    issued_at=NOW,
    retrieved_at=NOW,
    valid_from=NOW,
    valid_until=NOON,
    hazards=(),
    **CFG.limits.model_dump(),
)


@pytest.mark.parametrize("field", list(CFG.limits.model_dump()))
def test_late_breach(field: str) -> None:
    value = getattr(ROW, field) + (-1 if field == "visibility_nm" else 1)
    late = ROW.model_copy(
        update={
            "valid_from": NOON,
            "valid_until": NOON + timedelta(hours=3),
            field: value,
        }
    )
    results = evaluate([ROW, late], NOW, CFG)
    assert len(results) == 14
    assert results[0].status == Status.FAVORABLE
    assert results[1].status == Status.NOT_IDEAL
    assert results[1].worst[field] == late
    assert all(r.status == Status.UNKNOWN for r in results[2:])


def test_precedence() -> None:
    bad = ROW.model_copy(update={"gust_knots": 10, "wave_ft": None})
    result = evaluate([bad], NOW, CFG)[0]
    assert (
        result.status == Status.UNKNOWN
        and "outside preference gust_knots" in result.reasons
    )
    assert (
        evaluate(
            [bad.model_copy(update={"hazards": ("Gale Warning",)})],
            NOW,
            CFG,
            ["outage"],
        )[0].status
        == Status.BLOCKED
    )
    assert evaluate([ROW], NOW + timedelta(hours=2), CFG)[0].status == Status.UNKNOWN


@pytest.mark.parametrize(("month", "day", "hour"), [(3, 8, 2), (11, 1, 1)])
def test_dst(month: int, day: int, hour: int) -> None:
    cfg = CFG.model_copy(update={"windows": (Window(start=hour, end=5),)})
    result = evaluate([], datetime(2026, month, day, 8, tzinfo=UTC), cfg)[0]
    assert "ambiguous or nonexistent local boundary" in result.reasons
    assert result.status == Status.UNKNOWN


def test_clipped_uncertainty_and_hazard() -> None:
    late = ROW.model_copy(
        update={
            "valid_from": NOON,
            "valid_until": NOON + timedelta(hours=5),
            "hazards": ("Gale Warning",),
            "gust_knots": None,
            "issued_at": NOW - timedelta(hours=5),
        }
    )
    morning, extended = evaluate([ROW, late], NOW, CFG)[:2]
    assert not morning.evidence and extended.status == Status.BLOCKED
    assert all(e.start == NOON and e.end == extended.end for e in extended.evidence)
    assert {"Gale Warning", "missing gust_knots", "stale or future evidence"} <= {
        e.finding for e in extended.evidence
    }
    assert (
        extended.model_validate_json(extended.model_dump_json()).evidence
        == extended.evidence
    )


def test_conflict_provenance() -> None:
    other = ROW.model_copy(update={"wind_knots": 1, "source": "other"})
    result = evaluate([ROW, other], NOW, CFG)[0]
    assert result.status == Status.UNKNOWN
    (conflict,) = result.evidence
    assert conflict.finding == "conflicting wind_knots"
    assert set(conflict.sources) == {ROW.source, "other"}
