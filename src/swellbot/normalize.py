"""Normalize measured units without filling gaps or blending products."""

import json
import re
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from .models import MarineForecast, Measurement

FIELDS = {
    "windDirection": ("wind_direction_deg", "wmoUnit:degree_(angle)", 1),
    "primarySwellHeight": ("primary_swell_ft", "wmoUnit:m", 0.3048),
    "secondarySwellHeight": ("secondary_swell_ft", "wmoUnit:m", 0.3048),
    "primarySwellDirection": (
        "primary_swell_direction_deg",
        "wmoUnit:degree_(angle)",
        1,
    ),
    "secondarySwellDirection": (
        "secondary_swell_direction_deg",
        "wmoUnit:degree_(angle)",
        1,
    ),
    "wavePeriod": ("wave_period_s", "nwsUnit:s", 1),
    "wavePeriod2": ("wave_period2_s", "nwsUnit:s", 1),
    "windSpeed": ("wind_knots", "wmoUnit:km_h-1", 1.852),
    "windGust": ("gust_knots", "wmoUnit:km_h-1", 1.852),
    "waveHeight": ("wave_ft", "wmoUnit:m", 0.3048),
    "windWaveHeight": ("chop_ft", "wmoUnit:m", 0.3048),
    "visibility": ("visibility_nm", "wmoUnit:m", 1852),
}


def instant(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        raise ValueError("Missing offset")
    return dt.astimezone(UTC)


def interval(raw: str) -> tuple[datetime, datetime]:
    timestamp, duration = raw.split("/")
    start = instant(timestamp)
    match = re.fullmatch(
        r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration
    )
    if not match:
        raise ValueError("Unsupported duration")
    d, h, m, s = map(int, match.groups("0"))
    return start, start + timedelta(days=d, hours=h, minutes=m, seconds=s)


def grid_properties(raw: str, findings: list[str] | None = None) -> dict:
    """Discard every copy of repeated fields, keeping independent siblings."""
    ambiguous = False

    def members(pairs: list[tuple[str, object]]) -> dict[str, object]:
        nonlocal ambiguous
        seen = set()
        fields = {}
        for name, value in pairs:
            if name in seen:
                ambiguous = True
                fields.pop(name, None)
            else:
                fields[name] = value
                seen.add(name)
        return fields

    data = json.loads(raw, object_pairs_hook=members)
    if ambiguous and findings is not None:
        findings.append("grid duplicate fields")
    props = data.get("properties")
    if not isinstance(props, dict):
        raise ValueError("Unavailable grid properties")
    return props


def grid(
    raw: str,
    retrieved: datetime,
    *,
    location: str | None = None,
    findings: list[str] | None = None,
) -> list[MarineForecast]:
    props = grid_properties(raw, findings)
    issued = instant(props["updateTime"])
    records = []
    errors = []
    for name, (field, unit, divisor) in FIELDS.items():
        layer = props.get(name)
        if (
            not isinstance(layer, dict)
            or not isinstance(layer.get("values"), list)
            or not layer["values"]
        ):
            errors.append(f"{name} missing layer")
            continue
        if layer.get("uom") != unit:
            errors.append(f"{name} unsupported unit")
            continue
        for index, item in enumerate(layer["values"]):
            try:
                value = item["value"]
                if value is None:
                    errors.append(f"{name}[{index}] null")
                    continue
                if type(value) not in (int, float):
                    raise ValueError
                start, end = interval(item["validTime"])
                records.append(
                    MarineForecast(
                        source="NWS grid",
                        product="grid",
                        location=location,
                        native_field=name,
                        native_unit=unit,
                        issued_at=issued,
                        retrieved_at=retrieved,
                        valid_from=start,
                        valid_until=end,
                        **{field: value / divisor},
                    )
                )
            except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
                errors.append(f"{name}[{index}] invalid record")
    if findings is not None:
        findings.extend(errors)
    elif not records and errors:
        raise ValueError("No usable grid measurements")
    return records


class Observation(BaseModel):
    source: str
    observed_at: AwareDatetime
    retrieved_at: AwareDatetime
    wind_knots: Measurement | None
    gust_knots: Measurement | None
    wave_ft: Measurement | None


def buoy(raw: str, station: str, retrieved: datetime) -> Observation:
    header, units, row = raw.splitlines()[:3]
    if header.split()[6:9] != ["WSPD", "GST", "WVHT"] or units.split()[6:9] != [
        "m/s",
        "m/s",
        "m",
    ]:
        raise ValueError("Unexpected buoy columns")
    values = row.split()

    def convert(index: int, divisor: float) -> float | None:
        return None if values[index] == "MM" else float(values[index]) / divisor

    return Observation(
        source="NDBC " + station,
        observed_at=datetime(*map(int, values[:5]), tzinfo=UTC),
        retrieved_at=retrieved,
        wind_knots=convert(6, 1852 / 3600),
        gust_knots=convert(7, 1852 / 3600),
        wave_ft=convert(8, 0.3048),
    )


class Tide(BaseModel):
    source: str = "CO-OPS 9413745"
    retrieved_at: AwareDatetime
    at: AwareDatetime
    height_ft_mllw: float
    kind: Literal["H", "L"]


def tides(raw: str, retrieved: datetime) -> list[Tide]:
    events = []
    for item in json.loads(raw)["predictions"]:
        value = float(item["v"])
        if not isfinite(value):
            raise ValueError("Invalid tide")
        events.append(
            Tide(
                retrieved_at=retrieved,
                at=datetime.strptime(item["t"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC),
                height_ft_mllw=value,
                kind=item["type"],
            )
        )
    if not events:
        raise ValueError("Missing predictions")
    return events
