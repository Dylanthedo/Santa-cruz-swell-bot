"""Read-only local checks. This command has no release or override path."""

import argparse
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

import yaml

from .archive import readonly
from .assessment import archived_assessment
from .config import Settings
from .history import open_history
from .report import latest


def _check_assessments(db: sqlite3.Connection) -> None:
    """Compare stored facts one row at a time, without re-evaluating weather."""
    rows = db.execute("""
        SELECT r.location,r.at,w.location,w.window,w.start,w.end,w.status,w.details
        FROM results w JOIN runs r ON r.id=w.run_id
    """)
    for parent, stamp, location, window, start, end, status, raw in rows:
        archived_assessment(parent, stamp, location, window, start, end, status, raw)


def check_history(path: Path) -> None:
    with closing(readonly(path)) as db:
        if db.execute("PRAGMA user_version").fetchone() != (1,):
            raise ValueError("Incompatible schema")
        if (
            db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("History integrity check failed")
        # Compare the actual table definitions, including PK, unique and FK clauses.
        # A copied set of columns without constraints can pass foreign_key_check.
        schema = """SELECT name,sql FROM sqlite_master WHERE type='table'
                   AND name IN ('runs','results','outbox') ORDER BY name"""
        with closing(open_history(Path(":memory:"))) as reference:
            if db.execute(schema).fetchall() != reference.execute(schema).fetchall():
                raise ValueError("Incompatible table definitions")
        if db.execute("""SELECT 1 FROM outbox WHERE run_id IS NULL OR window IS NULL
                         UNION ALL SELECT 1 FROM results WHERE run_id IS NULL OR window IS NULL LIMIT 1""").fetchone():
            raise ValueError("Missing history key")
        try:
            _check_assessments(db)
        except (TypeError, ValueError, KeyError, OverflowError, RecursionError):
            raise ValueError("Invalid assessment record") from None
        if not latest(db, strict=True).windows:
            raise ValueError("No archived assessments")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--database", type=Path, default=Path("swellbot.sqlite3"))
    args = parser.parse_args(argv)
    print("RELEASE BLOCKED · no authorization, deployment or outbound delivery")
    try:
        cfg = Settings.load(args.config)
    except (ValueError, OSError, yaml.YAMLError):
        print("Configuration unavailable or invalid.")
        return 2
    print(
        "Area evidence supplied but unapproved."
        if cfg.candidate_area
        else "Rental area unspecified."
    )
    try:
        check_history(args.database)
    except (
        ValueError,
        TypeError,
        OSError,
        sqlite3.Error,
        KeyError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        print("History unavailable, empty, invalid or incompatible.")
        return 2
    print(
        "Local checks passed. Marine coverage and release approval remain unresolved."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
