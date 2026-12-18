from datetime import date

import pytest
from pydantic import ValidationError

from swellbot.geography import CandidateArea, Point, assess_area


def point(x: float, y: float) -> Point:
    return Point(longitude=x, latitude=y)


V = (point(0, 0), point(1, 0), point(1, 1), point(0, 1))
DAY = date(2026, 1, 1)


def area(vertices: tuple[Point, ...]) -> CandidateArea:
    return CandidateArea(
        source="synthetic geometry",
        observed_on=DAY,
        expires_on=DAY,
        zone="PZZ000",
        grid="TST/0,0",
        vertices=vertices,
    )


@pytest.mark.parametrize("vertices", [V, V[::-1]])
def test_area(vertices: tuple[Point, ...]) -> None:
    a = area(vertices)
    assert a.position(point(0.5, 0.5)) == "inside"
    assert a.position(point(1, 0.5)) == "boundary"
    assert a.position(point(2, 0.5)) == "outside"
    assert "zone missing" in assess_area(a, V[0], DAY, None, None)
    assert "grid matches" in assess_area(a, V[0], DAY, a.zone, a.grid)
    assert set(assess_area(a, V[0], date(2026, 2, 1), "wrong", "wrong")) == {
        "candidate area boundary",
        "area evidence outside date range",
        "zone mismatch",
        "grid mismatch",
    }


@pytest.mark.parametrize(
    "vertices", [V + V[:1], (V[0], V[2], V[1], V[3]), (V[0], V[1], point(2, 0))]
)
def test_invalid(vertices: tuple[Point, ...]) -> None:
    with pytest.raises(ValidationError):
        area(vertices)


def test_bad_point() -> None:
    with pytest.raises(ValidationError):
        point(181, 0)
