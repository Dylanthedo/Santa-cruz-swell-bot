"""Read-only local history commands."""

import argparse
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path

from .dashboard import write_snapshot
from .gaps import gap_report
from .notifications import simulate
from .report import latest
from .verification import accuracy


def readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["accuracy", "gaps", "report", "dashboard", "simulate"]
    )
    parser.add_argument("--database", type=Path, default=Path("swellbot.sqlite3"))
    parser.add_argument("--output", type=Path, default=Path("swellbot.local.html"))
    parser.add_argument("--location")
    parser.add_argument("--first", type=date.fromisoformat)
    parser.add_argument("--last", type=date.fromisoformat)
    args = parser.parse_args()
    if args.command == "gaps" and not (args.location and args.first and args.last):
        parser.error("gaps requires --location, --first and --last")
    if args.command == "dashboard" and not args.output.name.endswith(".local.html"):
        parser.error("Private dashboard files must end in .local.html")
    try:
        with closing(readonly(args.database)) as db:
            if args.command == "gaps":
                print(gap_report(db, args.location, args.first, args.last))
                return
            if args.command == "simulate":
                for message in simulate(db, datetime.now(UTC)):
                    print(message)
                return
            if args.command == "dashboard":
                write_snapshot(latest(db), args.output)
                return
            print(accuracy(db) if args.command == "accuracy" else latest(db).text())
    except FileExistsError:
        parser.error("Output exists. Select a new --output path.")
    except (sqlite3.Error, ValueError, KeyError, TypeError, OSError):
        parser.error("Unable to read compatible local history")


if __name__ == "__main__":
    main()
