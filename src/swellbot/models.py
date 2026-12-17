from datetime import UTC
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)


class Status(StrEnum):
    FAVORABLE = "FAVORABLE"
    NOT_IDEAL = "NOT_IDEAL"
    BLOCKED = "BLOCKED"
    UNKNOWN = "UNKNOWN"


type Measurement = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
type Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class MarineForecast(BaseModel):
    """One source's interval. None means unavailable, including for hazards."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    source: Label
    issued_at: AwareDatetime
    retrieved_at: AwareDatetime
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    wind_knots: Measurement | None = None
    gust_knots: Measurement | None = None
    wave_ft: Measurement | None = None
    chop_ft: Measurement | None = None
    visibility_nm: Measurement | None = None
    hazards: tuple[Label, ...] | None = None

    @model_validator(mode="after")
    def validate_times(self) -> Self:
        if self.valid_from.astimezone(UTC) >= self.valid_until.astimezone(UTC):
            raise ValueError("Forecast interval must have positive duration")
        if self.issued_at.astimezone(UTC) > self.retrieved_at.astimezone(UTC):
            raise ValueError("Forecast issued after retrieval")
        return self
