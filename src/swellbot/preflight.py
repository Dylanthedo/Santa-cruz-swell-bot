"""Read-only local checks. This command has no release or override path."""

import argparse
import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path
from typing import Never

import yaml

from .archive import readonly
from .config import Settings
from .evaluate import Result
from .history import open_history
from .normalize import instant
from .report import latest


def _reject_constant(_literal: str) -> Never:
    raise ValueError("Invalid JSON number")


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous assessment fields")
    return fields


def _check_assessments(db: sqlite3.Connection) -> None:
    """Compare stored facts one row at a time, without re-evaluating weather."""
    rows = db.execute("""
        SELECT r.location,r.at,w.location,w.window,w.start,w.end,w.status,w.details
        FROM results w JOIN runs r ON r.id=w.run_id
    """)
    for parent, stamp, location, window, start, end, status, raw in rows:
        if (
            not isinstance(parent, str)
            or not parent.strip()
            or location != parent
            or not isinstance(window, str)
            or not window.strip()
        ):
            raise ValueError("Invalid assessment key")
        instant(stamp)
        left, right = instant(start), instant(end)
        details = json.loads(
            raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant
        )
        if (
            not isinstance(details, dict)
            or left >= right
            or instant(details["start"]) != left
            or instant(details["end"]) != right
        ):
            raise ValueError("Invalid assessment bounds")
        result = Result.model_validate(details)
        if result.status != status or result.window != window:
            raise ValueError("Inconsistent assessment")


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
        if not latest(db).windows:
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
