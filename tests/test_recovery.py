"""Bounded fault drills. No real services or production history."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from swellbot import providers
from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.history import open_history, save
from swellbot.models import Status

NOW = datetime(2026, 1, 1, 9, tzinfo=UTC)
CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")


@pytest.mark.parametrize("persistent", [True, False])
def test_transient_retry_bound(
    monkeypatch: pytest.MonkeyPatch, persistent: bool
) -> None:
    pause = Mock()
    monkeypatch.setattr(providers, "sleep", pause)
    attempts = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("test", request=request)
        return httpx.Response(503 if persistent else 200, text="ok")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        if persistent:
            with pytest.raises(httpx.HTTPStatusError):
                providers.read(client, "https://example.invalid")
        else:
            assert providers.read(client, "https://example.invalid") == "ok"
    assert attempts == 2
    pause.assert_called_once_with(1)


def test_recover_after_interrupted_outbox(tmp_path: Path) -> None:
    path = tmp_path / "history.db"
    rows = evaluate([], NOW, CFG)
    rows[0] = rows[0].model_copy(update={"status": Status.FAVORABLE})
    with closing(open_history(path)) as db:
        db.execute(
            "CREATE TEMP TRIGGER fail BEFORE INSERT ON outbox BEGIN SELECT RAISE(ABORT,'interrupted'); END"
        )
        with pytest.raises(sqlite3.IntegrityError):
            save(db, "test", NOW, CFG, {}, [], [], rows)
    with closing(open_history(path)) as db:
        assert db.execute("SELECT count(*) FROM runs").fetchone() == (0,)
        save(db, "test", NOW, CFG, {}, [], [], rows)
    with closing(open_history(path)) as db:
        save(db, "test", NOW + timedelta(minutes=1), CFG, {}, [], [], rows)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM results").fetchone() == (28,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_day_of_polling_and_restore(tmp_path: Path) -> None:
    path = tmp_path / "history.db"
    backup = tmp_path / "backup.db"
    with closing(open_history(path)) as db:
        for tick in range(48):
            at = NOW + timedelta(minutes=30 * tick)
            rows = evaluate([], at, CFG, ["simulated outage"])
            assert len(rows) == 14 and all(r.status == Status.UNKNOWN for r in rows)
            save(db, "test", at, CFG, {}, [], ["simulated outage"], rows)
        with closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)
    with closing(open_history(backup)) as restored:
        assert restored.execute("SELECT count(*) FROM results").fetchone() == (672,)
        assert restored.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
        assert restored.execute("PRAGMA foreign_key_check").fetchall() == []
        assert restored.execute("PRAGMA quick_check").fetchone() == ("ok",)
