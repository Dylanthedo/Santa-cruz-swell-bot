"""Read-only local history commands."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from .report import latest
from .verification import accuracy


def readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["accuracy", "report"])
    parser.add_argument("--database", type=Path, default=Path("swellbot.sqlite3"))
    args = parser.parse_args()
    try:
        with closing(readonly(args.database)) as db:
            print(accuracy(db) if args.command == "accuracy" else latest(db).text())
    except (sqlite3.Error, ValueError, KeyError, TypeError, OSError):
        parser.error("Unable to read compatible local history")


if __name__ == "__main__":
    main()
