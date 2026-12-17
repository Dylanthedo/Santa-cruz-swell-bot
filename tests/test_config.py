from pathlib import Path

import pytest
from pydantic import ValidationError

from swellbot.__main__ import main
from swellbot.config import Settings

EXAMPLE = Path(__file__).parents[1] / "config.example.yaml"


def test_example() -> None:
    settings = Settings.load(EXAMPLE)
    assert settings.timezone.key == "America/Los_Angeles"
    assert (settings.forecast_days, settings.poll_minutes) == (7, 30)
    assert [(w.start, w.end) for w in settings.windows] == [(6, 12), (6, 15)]
    assert settings.limits.model_dump() == dict(
        wind_knots=5, gust_knots=8, wave_ft=2, chop_ft=1, visibility_nm=5
    )


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("start: 6", "start: 16"),
        ("poll_minutes: 30", "poll_minutes: false"),
        ("forecast_days: 7", "forecast_days: 0"),
        ("America/Los_Angeles", "Invalid/Zone"),
        ("wave_ft: 2", "wave_ft: -1"),
        ("chop_ft: 1", "chop_ft: .nan"),
        ("gust_knots", "gust_mph"),
    ],
)
def test_invalid_settings(tmp_path: Path, before: str, after: str) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(before, after), encoding="utf-8"
    )
    with pytest.raises(ValidationError):
        Settings.load(path)


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", str(EXAMPLE)]) == 0
    output = capsys.readouterr().out
    assert "06:00 - 12:00" in output and "06:00 - 15:00" in output


def test_missing_config(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--config", str(tmp_path / "missing.yaml")])
    assert error.value.code == 2


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("forecast_days: 7", "forecast_days: 7\nforecast_days: 8"),
        ("wind_knots: 5", "wind_knots: 5\n  wind_knots: 9"),
        ("start: 6", "start: 5, start: 6"),
        ("start: 6", "<<: {start: 5}, start: 6"),
        ("end: 15", "end: 12"),
        ("America/Los_Angeles", "2026-02-30"),
        ("America/Los_Angeles", "!!timestamp FAKE_SECRET"),
        ("America/Los_Angeles", "!!bool FAKE_SECRET"),
        ("America/Los_Angeles", "!!int ''"),
        ("America/Los_Angeles", "!!python/tuple [1]"),
        ("America/Los_Angeles", "FAKE_SECRET"),
        ("forecast_days: 7", "forecast_days: 7\ntoken: FAKE_SECRET"),
        ("forecast_days: 7", "forecast_days: 7\nFAKE_SECRET: invalid"),
        ("forecast_days: 7", "forecast_days: [FAKE_SECRET"),
    ],
)
def test_rejected_config_is_private(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], before: str, after: str
) -> None:
    path = tmp_path / "FAKE_SECRET.yaml"
    path.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(before, after), encoding="utf-8"
    )
    with pytest.raises(SystemExit) as error:
        main(["--config", str(path)])
    assert error.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert output.err and "FAKE_SECRET" not in output.err
    assert "Traceback" not in output.err


@pytest.mark.parametrize(
    "args", [["--config", "FAKE_SECRET.yaml"], ["--token", "FAKE_SECRET"]]
)
def test_cli_errors_hide_arguments(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "FAKE_SECRET" not in output.err
