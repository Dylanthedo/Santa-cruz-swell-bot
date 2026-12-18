from pathlib import Path
from typing import Any, Self
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from .geography import CandidateArea


class _SettingsLoader(yaml.SafeLoader):
    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[str, Any]:
        # Check merged keys too, before PyYAML can overwrite a preference.
        self.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in mapping:
                raise yaml.YAMLError("Configuration keys must be unique strings")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, frozen=True, hide_input_in_errors=True
    )


class Limits(Model):
    wind_knots: float = Field(ge=0, strict=True)
    gust_knots: float = Field(ge=0, strict=True)
    wave_ft: float = Field(ge=0, strict=True)
    chop_ft: float = Field(ge=0, strict=True)
    visibility_nm: float = Field(ge=0, strict=True)


class Window(Model):
    start: StrictInt = Field(ge=0, le=23)
    end: StrictInt = Field(ge=1, le=24)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.start >= self.end:
            raise ValueError("Window must end after it starts")
        return self


class Settings(Model):
    candidate_area: CandidateArea | None = None
    timezone: ZoneInfo
    forecast_days: StrictInt = Field(gt=0)
    poll_minutes: StrictInt = Field(gt=0)
    max_age_minutes: StrictInt = Field(gt=0)
    grid_max_age_minutes: StrictInt | None = Field(default=None, gt=0)
    alert_snapshot_minutes: StrictInt = Field(default=30, gt=0)
    observation_max_age_minutes: StrictInt = Field(default=120, gt=0)
    mop_max_age_minutes: StrictInt = Field(default=720, gt=0)
    windows: tuple[Window, ...] = Field(min_length=1)
    limits: Limits

    @model_validator(mode="after")
    def unique_windows(self) -> Self:
        if len(set(self.windows)) != len(self.windows):
            raise ValueError("Duplicate fishing windows")
        return self

    @classmethod
    def load(cls, path: Path) -> Self:
        try:
            data = yaml.load(path.read_text(encoding="utf-8"), Loader=_SettingsLoader)
        except (
            yaml.YAMLError,
            ValueError,
            OverflowError,
            RecursionError,
            LookupError,
            AttributeError,
            TypeError,
        ):
            # Malformed tags can raise native exceptions with raw input.
            raise yaml.YAMLError(
                "Invalid YAML or duplicate configuration key"
            ) from None
        return cls.model_validate(data)
