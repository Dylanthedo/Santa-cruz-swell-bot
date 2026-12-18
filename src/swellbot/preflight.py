"""Read-only local checks. This command has no release or override path."""

import argparse
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

import yaml

from .archive import readonly
from .config import Settings
from .report import latest


def check_history(path: Path) -> None:
    with closing(readonly(path)) as db:
        if db.execute("PRAGMA user_version").fetchone() != (1,):
            raise ValueError("Incompatible schema")
        if (
            db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("History integrity check failed")
        for query in (
            "SELECT id,location,at,settings,products,records,failures FROM runs LIMIT 0",
            "SELECT run_id,location,window,start,end,status,details FROM results LIMIT 0",
            "SELECT run_id,window,body FROM outbox LIMIT 0",
        ):
            db.execute(query)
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
    ):
        print("History unavailable, empty, invalid or incompatible.")
        return 2
    print(
        "Local checks passed. Marine coverage and release approval remain unresolved."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
