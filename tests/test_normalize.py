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


@pytest.mark.parametrize("station", ["46042", "46236", "46269"])
@pytest.mark.parametrize("suffix", [False, True])
def test_buoy_alignment(station: str, suffix: bool) -> None:
    header = "#YY MM DD hh mm WDIR WSPD GST WVHT"
    units = "#yr mo dy hr mn degT m/s m/s m"
    data = "2026 03 04 05 06 MM 1.0 MM 0.3048"
    if suffix:
        header += " DPD APD MWD PRES ATMP WTMP DEWP VIS PTDY TIDE"
        units += " sec sec degT hPa degC degC degC nmi hPa ft"
        data += " 10 8 200 1010 15 14 MM MM MM MM"
    raw = "\n".join([header, units, data])
    received = datetime(2026, 3, 4, 6, tzinfo=UTC)
    row = buoy(raw, station, received)
    assert row.observed_at == datetime(2026, 3, 4, 5, 6, tzinfo=UTC)
    assert row.source == "NDBC " + station and row.retrieved_at == received
    assert row.wind_knots == pytest.approx(3600 / 1852) and row.gust_knots is None
    assert row.wave_ft == 1
    assert buoy(raw.replace("0.3048", "MM"), station, received).wave_ft is None


@pytest.mark.parametrize(
    "old,new",
    [
        ("MM DD", "DD MM"),
        ("mo dy", "dy mo"),
        ("degT", "deg"),
        ("m/s m/s", "kt m/s"),
        (" 1 2 ", " 2 "),
        (" 4 5", " 4 5 6"),
        ("2026", "26"),
        (" DPD", ""),
    ],
)
def test_reject_shifted_buoy(old: str, new: str) -> None:
    raw = "#YY MM DD hh mm WDIR WSPD GST WVHT DPD\n#yr mo dy hr mn degT m/s m/s m sec\n2026 03 04 05 06 180 1 2 4 5"
    with pytest.raises(ValueError):
        buoy(raw.replace(old, new), "46269", NOW)
