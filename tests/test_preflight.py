import socket
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.history import open_history, save
from swellbot.preflight import main


@pytest.mark.parametrize(
    "case",
    [
        "missing config",
        "bad config",
        "missing history",
        "future schema",
        "wrong schema",
        "empty",
        "valid",
    ],
)
def test_never_release(
    tmp_path: Path,
    case: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(socket, "socket", None)
    config = Path(__file__).parents[1] / "config.example.yaml"
    path = tmp_path / "private.db"
    if case.endswith("config"):
        config = tmp_path / "missing.yaml"
        if case == "bad config":
            config.write_text("token: FAKE_SECRET", encoding="utf-8")
    elif case in {"future schema", "wrong schema"}:
        with closing(sqlite3.connect(path)) as db:
            db.execute(
                "PRAGMA user_version=2"
                if case == "future schema"
                else "PRAGMA user_version=1"
            )
    elif case != "missing history":
        with closing(open_history(path)) as db:
            if case == "valid":
                cfg = Settings.load(config)
                now = datetime(2026, 1, 1, tzinfo=UTC)
                save(db, "test", now, cfg, {}, [], [], evaluate([], now, cfg))
    before = path.read_bytes() if path.exists() else None
    assert main(["--config", str(config), "--database", str(path)]) == (
        1 if case == "valid" else 2
    )
    assert (path.read_bytes() if path.exists() else None) == before
    output = capsys.readouterr()
    assert "RELEASE BLOCKED" in output.out
    assert "FAKE_SECRET" not in output.out + output.err
