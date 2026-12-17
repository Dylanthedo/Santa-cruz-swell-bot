import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from swellbot.config import Settings
from swellbot.hazards import alerts
from swellbot.models import MarineForecast
from swellbot.quality import inspect_window

NOW = datetime(2026, 1, 1, tzinfo=UTC)
END = NOW + timedelta(hours=1)
CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
ROW = MarineForecast(
    source="boundary test",
    issued_at=NOW,
    retrieved_at=NOW,
    valid_from=NOW,
    valid_until=END,
    hazards=(),
    **CFG.limits.model_dump(),
)


def test_coverage() -> None:
    assert not inspect_window([ROW], NOW, END, NOW, CFG)[1]
    assert (
        "missing hazards"
        in inspect_window(
            [ROW.model_copy(update={"hazards": None})], NOW, END, NOW, CFG
        )[1]
    )
    assert (
        "missing chop_ft"
        in inspect_window([ROW], NOW, END + timedelta(seconds=1), NOW, CFG)[1]
    )
    other = ROW.model_copy(
        update={"wind_knots": 4, "issued_at": NOW - timedelta(hours=4)}
    )
    assert inspect_window([ROW, other], NOW, END, NOW, CFG)[1] == {
        "conflicting wind_knots",
        "stale or future evidence",
    }


def test_alert_survives_partial_failure() -> None:
    p = {
        "sent": NOW.isoformat(),
        "effective": NOW.isoformat(),
        "expires": END.isoformat(),
        "status": "Actual",
        "messageType": "Alert",
        "event": "Gale Warning",
    }
    rows, bad = alerts(
        json.dumps({"type": "FeatureCollection", "features": [{}, {"properties": p}]}),
        NOW,
    )
    assert bad and rows[0].hazards == ("Gale Warning",)
    assert inspect_window(rows, NOW, END, NOW, CFG)[2] == {"Gale Warning"}


def test_empty_alert_feed_is_not_clearance() -> None:
    assert alerts('{"type":"FeatureCollection","features":[]}', NOW) == ([], False)
