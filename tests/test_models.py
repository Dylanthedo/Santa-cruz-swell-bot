from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from swellbot.models import MarineForecast, Status

PACIFIC = ZoneInfo("America/Los_Angeles")
FIRST = datetime(2026, 11, 1, 1, 30, tzinfo=PACIFIC)
SECOND = FIRST.replace(fold=1)
BASE = dict(
    source="test",
    issued_at=FIRST,
    retrieved_at=FIRST,
    valid_from=FIRST,
    valid_until=SECOND,
)


def test_repeated_hour_and_missing_values() -> None:
    forecast = MarineForecast.model_validate(BASE)
    assert forecast.source == "test"
    assert forecast.issued_at == FIRST
    assert forecast.valid_until.fold == 1
    assert forecast.wind_knots is None and forecast.hazards is None
    assert MarineForecast.model_validate(BASE | {"hazards": []}).hazards == ()


@pytest.mark.parametrize(
    "change",
    [
        {"valid_until": FIRST},
        {"valid_from": SECOND, "valid_until": FIRST},
        {"issued_at": SECOND},
        {"retrieved_at": FIRST.replace(tzinfo=None)},
        {"source": "  "},
        {"visibility_nm": float("inf")},
        {"wind_knots": -1},
        {"gust_knots": True},
        {"wave_m": 1},
    ],
)
def test_invalid_forecast(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MarineForecast.model_validate(BASE | change)


def test_status_contract() -> None:
    assert set(Status) == {"FAVORABLE", "NOT_IDEAL", "BLOCKED", "UNKNOWN"}


def test_spring_forward_interval() -> None:
    start = datetime(2026, 3, 8, 1, 30, tzinfo=PACIFIC)
    end = datetime(2026, 3, 8, 3, 30, tzinfo=PACIFIC)
    forecast = MarineForecast(
        source="test",
        issued_at=start,
        retrieved_at=start,
        valid_from=start,
        valid_until=end,
    )
    assert forecast.valid_until.timestamp() - forecast.valid_from.timestamp() == 3600


@pytest.mark.parametrize("hazards", [None, ()])
def test_hazard_state_survives_json_round_trip(hazards: tuple[str, ...] | None) -> None:
    forecast = MarineForecast.model_validate(BASE | {"hazards": hazards})
    assert (
        MarineForecast.model_validate_json(forecast.model_dump_json()).hazards
        == hazards
    )


def test_spring_forward_rejects_same_instant() -> None:
    with pytest.raises(ValidationError, match="positive duration"):
        MarineForecast.model_validate(
            BASE
            | {
                "valid_from": "2026-03-08T02:30:00-08:00",
                "valid_until": "2026-03-08T03:30:00-07:00",
            }
        )
