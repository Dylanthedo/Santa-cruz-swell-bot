import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

import yaml
from pydantic import ValidationError

from .config import Settings


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse includes rejected command-line arguments in its diagnostics.
        super().error("Invalid arguments. Use --help for usage.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(prog="swellbot", description="Validate SwellBot configuration")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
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
    print(f"Configuration valid for {settings.timezone}, {settings.forecast_days} days")
    for window in settings.windows:
        print(f"{window.start:02}:00 - {window.end:02}:00")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
