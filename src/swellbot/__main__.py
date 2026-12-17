import argparse
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

import yaml
from pydantic import ValidationError

from .config import Settings
from .providers import Point
from .service import monitor


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse includes rejected command-line arguments in its diagnostics.
        super().error("Invalid arguments. Use --help for usage.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(prog="swellbot", description="Validate SwellBot configuration")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--once",
        action="store_true",
        help="Read public products once and store local history",
    )
    modes.add_argument(
        "--watch",
        action="store_true",
        help="Repeat in the foreground until interrupted",
    )
    parser.add_argument("--point", nargs=2, type=float, metavar=("LAT", "LON"))
    parser.add_argument("--database", type=Path, default=Path("swellbot.sqlite3"))
    args = parser.parse_args(argv)
    try:
        settings = Settings.load(args.config)
    except OSError:
        parser.exit(2, "swellbot: Cannot read configuration file.\n")
    except yaml.YAMLError:
        parser.exit(2, "swellbot: Invalid YAML or duplicate configuration key.\n")
    except ValidationError:
        parser.exit(
            2, "swellbot: Invalid configuration. Check fields and fishing windows.\n"
        )
    if args.once or args.watch:
        if not args.point:
            parser.exit(2, "swellbot: Monitoring requires --point LAT LON.\n")
        try:
            point = Point(latitude=args.point[0], longitude=args.point[1])
            monitor(args.database, settings, point, args.watch)
        except ValidationError:
            parser.exit(2, "swellbot: Invalid point.\n")
        except (sqlite3.Error, OSError, ValueError, OverflowError):
            parser.exit(
                1,
                "swellbot: Run failed. Check history, active monitors and configuration.\n",
            )
        except KeyboardInterrupt:
            return 130
        return 0
    print(f"Configuration valid for {settings.timezone}, {settings.forecast_days} days")
    for window in settings.windows:
        print(f"{window.start:02}:00 - {window.end:02}:00")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
