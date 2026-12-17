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
