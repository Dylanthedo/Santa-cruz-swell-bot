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


@pytest.mark.parametrize("mode", ["backup", "stripped", "stripped orphan", "orphan"])
def test_backup_constraints(
    tmp_path: Path, mode: str, capsys: pytest.CaptureFixture[str]
) -> None:
    config = Path(__file__).parents[1] / "config.example.yaml"
    cfg = Settings.load(config)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    path = tmp_path / "copy.db"
    with (
        closing(open_history(tmp_path / "source.db")) as db,
        closing(sqlite3.connect(path)) as copy,
    ):
        save(db, "test", now, cfg, {}, [], [], evaluate([], now, cfg))
        db.backup(copy)
        with copy:
            if mode.startswith("stripped"):
                for table in ("outbox", "results", "runs"):
                    copy.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
                    copy.execute(f"CREATE TABLE {table} AS SELECT * FROM old_{table}")
                    copy.execute(f"DROP TABLE old_{table}")
            if "orphan" in mode:
                copy.execute("PRAGMA foreign_keys=OFF")
                copy.execute("INSERT INTO outbox VALUES(99,'missing','test')")
    before = path.read_bytes()
    assert main(["--config", str(config), "--database", str(path)]) == (
        1 if mode == "backup" else 2
    )
    assert path.read_bytes() == before
    assert "RELEASE BLOCKED" in capsys.readouterr().out


@pytest.mark.parametrize(
    "case",
    [
        "healthy",
        "legacy",
        "offset",
        "crossed",
        "empty location",
        "window",
        "status",
        "unknown",
        "reversed",
        "naive",
        "naive run",
        "start",
        "end",
        "malformed",
        "missing",
        "duplicate",
        "numeric",
        "NaN",
        "Infinity",
        "-Infinity",
        "extension",
        "nested",
    ],
)
def test_older_assessment_integrity(
    tmp_path: Path, case: str, capsys: pytest.CaptureFixture[str]
) -> None:
    import json
    from datetime import timedelta, timezone

    config = Path(__file__).parents[1] / "config.example.yaml"
    cfg = Settings.load(config)
    now = datetime(2026, 1, 1, 13, tzinfo=UTC)
    path = tmp_path / "private.db"
    with closing(open_history(path)) as db:
        for i, place in enumerate(("PRIVATE_MARKER", "second")):
            at = now + timedelta(hours=i)
            save(db, place, at, cfg, {}, [], [], evaluate([], at, cfg))
        row, start, end, raw = db.execute(
            "SELECT rowid,start,end,details FROM results WHERE run_id=1 ORDER BY rowid LIMIT 1"
        ).fetchone()
        details = json.loads(raw)
        if case == "legacy":
            del details["evidence"]
        if case == "offset":
            details["start"] = (
                datetime.fromisoformat(start)
                .astimezone(timezone(timedelta(hours=-8)))
                .isoformat()
            )
        if case == "reversed":
            start, end = end, start
            details.update(start=start, end=end)
        if case == "naive":
            start = datetime.fromisoformat(start).replace(tzinfo=None).isoformat()
        if case == "naive run":
            db.execute("UPDATE runs SET at='2026-01-01T13:00:00' WHERE id=1")
        if case in {"start", "end"}:
            details[case] = (
                datetime.fromisoformat(details[case]) + timedelta(minutes=1)
            ).isoformat()
        if case == "numeric":
            details["start"] = datetime.fromisoformat(start).timestamp()
        if case == "window":
            details["window"] = "PRIVATE_MARKER"
        if case == "crossed":
            db.execute("UPDATE results SET location='second' WHERE rowid=?", (row,))
        if case == "empty location":
            db.execute("UPDATE runs SET location='' WHERE id=1")
            db.execute("UPDATE results SET location='' WHERE run_id=1")
        if case in {"status", "unknown"}:
            db.execute(
                "UPDATE results SET status=? WHERE rowid=?",
                ("BLOCKED" if case == "status" else "PRIVATE_MARKER", row),
            )
        if case in {"NaN", "Infinity", "-Infinity"}:
            details["PRIVATE_MARKER"] = {"nested": [float(case)]}
        if case == "extension":
            details["PRIVATE_MARKER"] = {
                "nested": [1.5, "NaN", "Infinity", "-Infinity"]
            }
        payload = {
            "duplicate": '{"status":"PRIVATE_MARKER",' + json.dumps(details)[1:],
            "malformed": "PRIVATE_MARKER",
            "missing": None,
            "nested": "[" * 20000 + "PRIVATE_MARKER",
        }.get(case, json.dumps(details))
        db.execute(
            "UPDATE results SET start=?,end=?,details=? WHERE rowid=?",
            (start, end, payload, row),
        )
        db.commit()
    before = path.read_bytes()
    expected = 1 if case in {"healthy", "legacy", "offset", "extension"} else 2
    assert main(["--config", str(config), "--database", str(path)]) == expected
    output = capsys.readouterr()
    assert "RELEASE BLOCKED" in output.out
    assert len(output.out + output.err) < 512
    assert "PRIVATE_MARKER" not in output.out + output.err
    assert path.read_bytes() == before
