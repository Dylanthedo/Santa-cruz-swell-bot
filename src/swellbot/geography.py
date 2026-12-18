"""Local planar candidate polygons. A point match never establishes permission."""

from datetime import date
from fractions import Fraction
from itertools import combinations
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Point(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
    )
    latitude: float = Field(ge=-90, le=90, strict=True)
    longitude: float = Field(ge=-180, le=180, strict=True)

    @property
    def key(self) -> str:
        return f"{self.latitude},{self.longitude}"


def turn(a: Point, b: Point, c: Point) -> int:
    x, y, u, v, w, z = (
        Fraction(str(t)) for p in (a, b, c) for t in (p.longitude, p.latitude)
    )
    cross = (u - x) * (z - y) - (v - y) * (w - x)
    return (cross > 0) - (cross < 0)


def touches(a: Point, b: Point, c: Point) -> bool:
    return (
        turn(a, b, c) == 0
        and min(a.latitude, b.latitude) <= c.latitude <= max(a.latitude, b.latitude)
        and min(a.longitude, b.longitude)
        <= c.longitude
        <= max(a.longitude, b.longitude)
    )


def intersects(a: Point, b: Point, c: Point, d: Point) -> bool:
    return (
        touches(a, b, c)
        or touches(a, b, d)
        or touches(c, d, a)
        or touches(c, d, b)
        or (turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0)
    )


class CandidateArea(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )
    source: str = Field(min_length=1)
    observed_on: date
    expires_on: date
    zone: str = Field(pattern=r"^PZZ[0-9]{3}$")
    grid: str = Field(pattern=r"^[A-Z]{3}/[0-9]+,[0-9]+$")
    vertices: tuple[Point, ...] = Field(min_length=3, max_length=100)

    @model_validator(mode="after")
    def validate_area(self) -> Self:
        v = self.vertices
        if self.expires_on < self.observed_on or len(set(v)) != len(v):
            raise ValueError("Invalid dates or duplicate vertices")
        if max(p.longitude for p in v) - min(p.longitude for p in v) >= 180:
            raise ValueError("Only local polygons supported")
        for i in range(len(v)):
            if not turn(v[i - 2], v[i - 1], v[i]):
                raise ValueError("Degenerate edge")
        for i, j in combinations(range(len(v)), 2):
            if j - i not in (1, len(v) - 1) and intersects(
                v[i - 1], v[i], v[j - 1], v[j]
            ):
                raise ValueError("Crossing edges")
        return self

    def position(self, p: Point) -> str:
        winding = 0
        for i, b in enumerate(self.vertices):
            a = self.vertices[i - 1]
            if touches(a, b, p):
                return "boundary"
            if a.latitude <= p.latitude < b.latitude and turn(a, b, p) > 0:
                winding += 1
            if b.latitude <= p.latitude < a.latitude and turn(a, b, p) < 0:
                winding -= 1
        return "inside" if winding else "outside"


def area_dates(area: CandidateArea | None, poll: date, target: date) -> str:
    """Describe date coverage only, independently of geometry or permission."""
    if area is None:
        return "Area dates unavailable (no candidate area)"
    if poll < area.observed_on:
        return "Area dates unverified (future observation at poll)"
    if poll > area.expires_on:
        return "Area evidence expired at poll"
    if target > area.expires_on:
        return "Area evidence expired for target date"
    if target < area.observed_on:
        return "Area evidence unavailable before observation"
    return "Area dates within range (dates only)"


def assess_area(
    area: CandidateArea | None,
    point: Point,
    day: date,
    zone: str | None,
    grid: str | None,
) -> tuple[str, ...]:
    if area is None:
        return ("no candidate area configured",)
    checks = ["candidate area " + area.position(point)]
    if not area.observed_on <= day <= area.expires_on:
        checks.append("area evidence outside date range")
    for name, expected, actual in (
        ("zone", area.zone, zone),
        ("grid", area.grid, grid),
    ):
        checks.append(
            name
            + (
                " missing"
                if not actual
                else " matches"
                if actual == expected
                else " mismatch"
            )
        )
    return tuple(checks)


def discovery_error(data: dict, point: Point) -> str | None:
    geometry = data.get("geometry")
    if geometry is None:
        return "point geometry missing"
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        return "point geometry malformed"
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) != 2:
        return "point geometry malformed"
    try:
        returned = Point(longitude=coords[0], latitude=coords[1])
    except ValueError:
        return "point geometry malformed"
    return None if returned == point else "point geometry mismatch"
