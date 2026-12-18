import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from swellbot.__main__ import main
from swellbot.config import Settings
from swellbot.history import open_history
from swellbot.providers import Point
from swellbot.service import monitor, run_once

EXAMPLE = Path(__file__).parents[1] / "config.example.yaml"
CFG = Settings.load(EXAMPLE)
POINT = Point(latitude=0, longitude=0)
NOW = datetime(2026, 1, 1, 13, tzinfo=UTC)


@pytest.mark.parametrize("warning", [False, True])
def test_outage(tmp_path: Path, warning: bool) -> None:
    def send(request: httpx.Request) -> httpx.Response:
        if warning and request.url.path == "/alerts/active":
            p = {
                "sent": NOW.isoformat(),
                "effective": NOW.isoformat(),
                "expires": "2026-01-01T22:00Z",
                "status": "Actual",
                "messageType": "Alert",
                "event": "Gale Warning",
            }
            return httpx.Response(
                200, json={"type": "FeatureCollection", "features": [{"properties": p}]}
            )
        return httpx.Response(404)

    with (
        closing(open_history(tmp_path / "run.db")) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        rows = run_once(db, CFG, POINT, client, lambda: NOW)
        assert rows[0].status == ("BLOCKED" if warning else "UNKNOWN")
        assert db.execute("SELECT count(*) FROM results").fetchone() == (14,)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


def test_lock(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "run.db.lock.db")) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError):
            monitor(tmp_path / "run.db", CFG, POINT, False)


def test_require_point() -> None:
    with pytest.raises(SystemExit) as error:
        main(["--config", str(EXAMPLE), "--once"])
    assert error.value.code == 2


def test_polling_skips_missed_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import Mock

    from swellbot import service

    period = CFG.poll_minutes * 60
    ticks = Mock(side_effect=[0, period + 5, 2 * period])
    sleep = Mock()
    run = Mock(side_effect=[[], KeyboardInterrupt])
    monkeypatch.setattr(service, "run_once", run)
    monkeypatch.setattr(service, "time", Mock(monotonic=ticks, sleep=sleep))
    with pytest.raises(KeyboardInterrupt):
        monitor(tmp_path / "watch.db", CFG, POINT, True)
    sleep.assert_called_once_with(period - 5)
    assert run.call_count == 2


def test_grid_warning_survives_other_failures(tmp_path: Path) -> None:
    from swellbot.providers import NWS

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/"):
            return httpx.Response(
                200,
                json={
                    "geometry": {"type": "Point", "coordinates": [0, 0]},
                    "properties": {"forecastGridData": NWS + "/gridpoints/TEST/1,1"},
                },
            )
        if request.url.path.startswith("/gridpoints/"):
            data = {
                "updateTime": NOW.isoformat(),
                "windSpeed": {"uom": "unsupported"},
                "hazards": {
                    "values": [
                        {
                            "validTime": NOW.isoformat() + "/PT6H",
                            "value": [{}, {"phenomenon": "SC", "significance": "Y"}],
                        }
                    ]
                },
            }
            return httpx.Response(200, json={"properties": data})
        return httpx.Response(404)

    with (
        closing(open_history(tmp_path / "run.db")) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        rows = run_once(db, CFG, POINT, client, lambda: NOW)
        assert rows[0].status == "BLOCKED"
        assert "Small Craft Advisory" in rows[0].reasons
        assert (
            "regional grid warnings with unverified applicability"
            in rows[0].diagnostics
        )
        assert rows[0].grid_hazard_check == "grid hazard coverage incomplete"
        regional = json.loads(db.execute("SELECT records FROM runs").fetchone()[0])[0]
        assert (
            regional["location"] is None
            and regional["product"] == "regional grid hazards"
        )
        assert rows[2].status == "UNKNOWN"
