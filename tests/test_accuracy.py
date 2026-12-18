from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.archive import readonly
from swellbot.config import Settings
from swellbot.history import open_history, save
from swellbot.models import MarineForecast
from swellbot.normalize import Observation
from swellbot.verification import accuracy


@pytest.mark.parametrize(
    ("offset", "station", "expected"),
    [(1, "46269", True), (2, "46269", False), (1, "46236", False), (0, "46269", False)],
)
def test_accuracy(tmp_path: Path, offset: int, station: str, expected: bool) -> None:
    path = tmp_path / "archive.db"
    start = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        wave_ft=1,
        issued_at=start,
        retrieved_at=start,
        valid_from=start,
        valid_until=start + 2 * h,
    )
    obs = Observation(
        source="NDBC " + station,
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=start + offset * h,
        retrieved_at=start + 3 * h,
    )
    with closing(open_history(path)) as db:
        assert "Insufficient" in accuracy(db)
        for n in (0, 1):
            save(db, key, start + timedelta(minutes=n), cfg, {}, [row], [], [])
        save(
            db,
            key,
            start + 3 * h,
            cfg,
            {"normalized_point_buoy": obs.model_dump_json()},
            [],
            [],
            [],
        )
    with closing(readonly(path)) as db:
        assert (
            "n=1 | bias -1.00 | MAE 1.00" if expected else "Insufficient"
        ) in accuracy(db)
