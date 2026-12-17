"""Local append-only history. One transaction per assessment."""

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from .config import Settings
from .evaluate import Result
from .models import MarineForecast, Status
from .notifications import preview


def open_history(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > 1:
        db.close()
        raise ValueError("Newer database schema")
    if not version:
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS runs(
          id INTEGER PRIMARY KEY, location TEXT, at TEXT, settings TEXT,
          products TEXT, records TEXT, failures TEXT, UNIQUE(location,at));
        CREATE TABLE IF NOT EXISTS results(
          run_id INTEGER REFERENCES runs, location TEXT, window TEXT,
          start TEXT,end TEXT,status TEXT,details TEXT,PRIMARY KEY(run_id,window));
        CREATE INDEX IF NOT EXISTS by_window ON results(location,window,run_id);
        CREATE TABLE IF NOT EXISTS outbox(
          run_id INTEGER,window TEXT,body TEXT,PRIMARY KEY(run_id,window),
          FOREIGN KEY(run_id,window) REFERENCES results);
        PRAGMA user_version=1;
        COMMIT;
        """)
    return db


def save(
    db: sqlite3.Connection,
    location: str,
    at: datetime,
    cfg: Settings,
    products: dict[str, str],
    rows: Sequence[MarineForecast],
    failures: Sequence[str],
    results: Sequence[Result],
) -> None:
    if at.tzinfo is None:
        raise ValueError("Aware run time required")
    stamp = at.astimezone(UTC).isoformat()
    with db:
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute(
            "SELECT max(at) FROM runs WHERE location=?", (location,)
        ).fetchone()[0]
        if latest and stamp <= latest:
            raise ValueError("Duplicate or out-of-order assessment")
        run = db.execute(
            "INSERT INTO runs(location,at,settings,products,records,failures) VALUES(?,?,?,?,?,?)",
            (
                location,
                stamp,
                cfg.model_dump_json(),
                json.dumps(products),
                json.dumps([r.model_dump(mode="json") for r in rows]),
                json.dumps(list(failures)),
            ),
        ).lastrowid
        for result in results:
            prior = db.execute(
                "SELECT status FROM results WHERE location=? AND window=? ORDER BY run_id DESC LIMIT 1",
                (location, result.window),
            ).fetchone()
            body = preview(Status(prior[0]) if prior else None, result)
            db.execute(
                "INSERT INTO results VALUES(?,?,?,?,?,?,?)",
                (
                    run,
                    location,
                    result.window,
                    result.start.isoformat(),
                    result.end.isoformat(),
                    result.status,
                    result.model_dump_json(),
                ),
            )
            if body:
                db.execute(
                    "INSERT INTO outbox VALUES(?,?,?)", (run, result.window, body)
                )
