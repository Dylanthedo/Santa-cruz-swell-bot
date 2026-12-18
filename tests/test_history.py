import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.history import open_history, save

CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_atomic_history(tmp_path: Path) -> None:
    path = tmp_path / "test.sqlite3"
    results = evaluate([], NOW, CFG)
    with closing(open_history(path)) as db:
        with pytest.raises(sqlite3.IntegrityError):
            save(db, "test", NOW, CFG, {}, [], [], results * 2)
        assert db.execute("SELECT count(*) FROM runs").fetchone() == (0,)
        save(db, "test", NOW, CFG, {}, [], ["outage"], results)
    with closing(open_history(path)) as db:
        assert db.execute("SELECT count(*) FROM results").fetchone() == (14,)
        with pytest.raises(ValueError):
            save(db, "test", NOW, CFG, {}, [], [], results)


def test_local_transition_queue(tmp_path: Path) -> None:
    from datetime import timedelta

    from swellbot.models import Status

    path = tmp_path / "queue.db"
    result = evaluate([], NOW, CFG)[0]
    for i, state in enumerate(
        [
            Status.UNKNOWN,
            Status.FAVORABLE,
            Status.FAVORABLE,
            Status.UNKNOWN,
            Status.UNKNOWN,
            Status.FAVORABLE,
            Status.BLOCKED,
            Status.NOT_IDEAL,
        ]
    ):
        with closing(open_history(path)) as db:
            save(
                db,
                "test",
                NOW + timedelta(minutes=i),
                CFG,
                {},
                [],
                [],
                [result.model_copy(update={"status": state})],
            )
    with closing(open_history(path)) as db:
        bodies = [
            row[0] for row in db.execute("SELECT body FROM outbox ORDER BY run_id")
        ]
        assert [body.split(" | ")[1] for body in bodies] == [
            "FAVORABLE",
            "UNKNOWN",
            "FAVORABLE",
            "BLOCKED",
        ]
        assert all("No guarantee" in body for body in bodies)


def test_archived_report(tmp_path: Path) -> None:
    from swellbot.models import MarineForecast
    from swellbot.report import latest

    with closing(open_history(tmp_path / "report.db")) as db:
        assert "No archived" in latest(db).text()
        start = NOW.replace(hour=20)
        row = MarineForecast(
            source="test source",
            issued_at=NOW,
            retrieved_at=NOW,
            valid_from=start,
            valid_until=start.replace(hour=23),
            gust_knots=9,
        )
        save(db, "test", NOW, CFG, {}, [row], [], evaluate([row], NOW, CFG))
        report = latest(db)
        assert len(report.windows) == 14
        assert "cannot guarantee" in report.text()
        assert "Gusts 9.00 kn" not in " ".join(report.windows[2][2])
        assert "Gusts 9.00 kn" in " ".join(report.windows[3][2])
        assert "12:00 PST" in report.text() and "Gusts 9.00 kn" in report.text()
        assert (
            "test source" in report.text() and "Visibility unavailable" in report.text()
        )
        assert "outside preference gust_knots" in report.text()


def test_simulation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import socket
    from datetime import timedelta

    from swellbot.archive import readonly
    from swellbot.models import Status
    from swellbot.notifications import simulate

    monkeypatch.setattr(socket, "socket", None)
    path = tmp_path / "simulation.db"
    row = evaluate([], NOW, CFG)[2]
    minute = timedelta(minutes=1)

    def add(i: int, state: Status) -> None:
        with closing(open_history(path)) as db:
            save(
                db,
                "test",
                NOW + i * minute,
                CFG,
                {},
                [],
                [],
                [row.model_copy(update={"status": state})],
            )

    add(0, Status.FAVORABLE)
    with closing(readonly(path)) as db:
        assert len(simulate(db, NOW)) == 1
        assert not simulate(db, NOW + 30 * minute)
        assert not simulate(db, NOW - minute)
        add(1, Status.FAVORABLE)
        assert not simulate(db, NOW + minute)
        add(2, Status.BLOCKED)
        (preview,) = simulate(db, NOW + 2 * minute)
        assert "BLOCKED" in preview and "SIMULATION ONLY" in preview
        assert db.total_changes == 0
