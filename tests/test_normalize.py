import json
from datetime import UTC, datetime, timedelta

import pytest

from swellbot.normalize import buoy, grid, instant, interval, tides

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_intervals() -> None:
    assert interval("2025-12-31T16:00-08:00/P1DT2H") == (NOW, NOW + timedelta(hours=26))
    with pytest.raises(ValueError):
        instant("2026-01-01")


@pytest.mark.parametrize(
    ("key", "unit", "value", "field"),
    [
        ("windSpeed", "km_h-1", 1.852, "wind_knots"),
        ("windGust", "km_h-1", 1.852, "gust_knots"),
        ("visibility", "m", 1852, "visibility_nm"),
        ("waveHeight", "m", 0.3048, "wave_ft"),
        ("windWaveHeight", "m", 0.3048, "chop_ft"),
    ],
)
def test_units(key: str, unit: str, value: float, field: str) -> None:
    payload = json.dumps(
        {
            "properties": {
                "updateTime": NOW.isoformat(),
                key: {
                    "uom": "wmoUnit:" + unit,
                    "values": [
                        {"value": value, "validTime": NOW.isoformat() + "/PT1H"},
                        {"value": None},
                    ],
                },
            }
        }
    )
    (row,) = grid(payload, NOW)
    assert getattr(row, field) == 1
    assert row.hazards is None
    with pytest.raises(ValueError):
        grid(payload.replace("wmoUnit", "bad"), NOW)


def test_context_only() -> None:
    row = buoy(
        "#YY MM DD hh mm WDIR WSPD GST WVHT\n#yr mo dy hr mn degT m/s m/s m\n2026 01 01 00 00 MM MM MM 0.3048",
        "test",
        NOW,
    )
    assert row.wave_ft == 1 and row.wind_knots is None
    (event,) = tides(
        '{"predictions":[{"t":"2026-01-01 00:00","v":"-1","type":"L"}]}', NOW
    )
    assert event.at == NOW and event.height_ft_mllw == -1
