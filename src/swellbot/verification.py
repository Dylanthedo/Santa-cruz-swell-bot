"""Offline pairing only. Scores never enter fishing decisions."""

from datetime import UTC

from pydantic import BaseModel

from .models import MarineForecast
from .normalize import Observation


class WavePair(BaseModel):
    forecast: MarineForecast
    observation: Observation
    lead_seconds: float
    error_ft: float


def wave_pair(forecast: MarineForecast, observation: Observation) -> WavePair | None:
    """One previously available prediction at the published Point Santa Cruz position."""
    at = observation.observed_at.astimezone(UTC)
    if (
        forecast.product != "grid"
        or forecast.source != "NWS grid"
        or forecast.location != "36.934,-122.034"
        or observation.source != "NDBC 46269"
        or forecast.wave_ft is None
        or observation.wave_ft is None
        or not forecast.valid_from.astimezone(UTC)
        <= at
        < forecast.valid_until.astimezone(UTC)
        or forecast.retrieved_at.astimezone(UTC) >= at
        or observation.retrieved_at.astimezone(UTC) < at
    ):
        return None
    return WavePair(
        forecast=forecast,
        observation=observation,
        lead_seconds=(at - forecast.issued_at.astimezone(UTC)).total_seconds(),
        error_ft=forecast.wave_ft - observation.wave_ft,
    )
