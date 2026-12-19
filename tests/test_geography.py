from datetime import date
from pathlib import Path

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


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("valid", "grid matches"),
        ("missing", "point geometry missing"),
        ("bad", "point geometry malformed"),
        ("swapped", "point geometry mismatch"),
        ("warning", "point geometry mismatch"),
        ("zone", "zone mismatch"),
        ("grid", "grid mismatch"),
        ("edge", "candidate area boundary"),
        ("outside", "candidate area outside"),
    ],
)
def test_discovery_history_and_console(
    case: str,
    expected: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import json
    from contextlib import closing
    from datetime import UTC, datetime, timedelta

    import httpx

    from swellbot import service
    from swellbot.config import Settings
    from swellbot.history import open_history
    from swellbot.providers import NWS

    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml").model_copy(
        update={"candidate_area": area(V)}
    )
    p = point({"edge": 0, "outside": 2}.get(case, 0.75), 0.25)
    now = datetime(2026, 1, 1, 13, tzinfo=UTC)

    def send(req: httpx.Request) -> httpx.Response:
        if req.url.path.startswith("/points/"):
            geo = {"type": "Point", "coordinates": [p.longitude, p.latitude]}
            if case in {"swapped", "warning"}:
                geo["coordinates"] = [p.latitude, p.longitude]
            data = {
                "properties": {
                    "forecastZone": NWS
                    + "/zones/forecast/"
                    + ("PZZ535" if case == "zone" else "PZZ000"),
                    "forecastGridData": NWS + "/gridpoints/TST/0,0",
                }
            }
            if case != "missing":
                data["geometry"] = {} if case == "bad" else geo
            return httpx.Response(200, json=data)
        if req.url.path.startswith("/gridpoints/"):
            assert case not in {"missing", "bad", "swapped", "warning"}
            return httpx.Response(
                200,
                json={
                    "properties": {
                        "gridId": "TST",
                        "gridX": int(case == "grid"),
                        "gridY": 0,
                    }
                },
            )
        if case == "warning" and "point" in req.url.params:
            alert = {
                "event": "Gale Warning",
                "status": "Actual",
                "messageType": "Alert",
                "sent": now.isoformat(),
                "effective": now.isoformat(),
                "expires": (now + timedelta(hours=6)).isoformat(),
            }
            return httpx.Response(
                200,
                json={
                    "type": "FeatureCollection",
                    "updated": now.isoformat(),
                    "features": [{"properties": alert}],
                },
            )
        return httpx.Response(404)

    path = tmp_path / "demo.db"
    client = httpx.Client(transport=httpx.MockTransport(send))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    run = service.run_once
    monkeypatch.setattr(
        service, "run_once", lambda *args: run(*args, clock=lambda: now)
    )
    service.monitor(path, cfg, p, False)
    assert expected in capsys.readouterr().out
    with closing(open_history(path)) as db:
        details = json.loads(
            db.execute(
                "SELECT details FROM results ORDER BY start,end LIMIT 1"
            ).fetchone()[0]
        )
        assert expected in details["diagnostics"]
        if case in {"missing", "bad", "swapped", "warning"}:
            assert (
                "grid matches" not in details["diagnostics"]
                and "zone matches" not in details["diagnostics"]
            )
        assert details["status"] == ("BLOCKED" if case == "warning" else "UNKNOWN")


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "case",
    [
        "geometry",
        "type",
        "coordinates",
        "properties",
        "forecastGridData",
        "forecastZone",
        "clean",
    ],
)
def test_duplicate_discovery_routes(case: str, reverse: bool) -> None:
    import json
    from contextlib import closing
    from datetime import UTC, datetime, timedelta

    import httpx

    from swellbot.config import Settings
    from swellbot.history import open_history
    from swellbot.providers import NWS
    from swellbot.service import run_once

    candidate = area(V).model_copy(update={"zone": "PZZ535"})
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml").model_copy(
        update={"candidate_area": candidate}
    )
    p = point(0.5, 0.25)
    now = datetime(2026, 1, 1, 13, tzinfo=UTC)
    geometry = {"type": "Point", "coordinates": [p.longitude, p.latitude]}
    props = {
        "forecastGridData": NWS + "/gridpoints/TST/0,0",
        "forecastZone": NWS + "/zones/forecast/PZZ535",
    }
    data = {"geometry": geometry, "properties": props}
    raw = json.dumps(data)
    if case != "clean":
        good = (data | geometry | props)[case]
        bad = {
            "geometry": {},
            "type": "PRIVATE_MARKER",
            "coordinates": [0, 0],
            "properties": {},
            "forecastGridData": NWS + "/gridpoints/OTHER/1,2",
            "forecastZone": NWS + "/zones/forecast/PZZ000",
        }[case]
        fields = [json.dumps(case) + ": " + json.dumps(v) for v in (good, bad)]
        raw = raw.replace(
            fields[0], ", ".join(reversed(fields) if reverse else fields), 1
        )
    routes = []

    def send(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.path.startswith("/points/"):
            return httpx.Response(200, text=raw)
        if url.path.startswith("/gridpoints/"):
            routes.append(url.path)
            return httpx.Response(
                200,
                json={
                    "properties": {
                        "gridId": "TST",
                        "gridX": 0,
                        "gridY": 0,
                        "updateTime": now.isoformat(),
                        "windSpeed": {
                            "uom": "wmoUnit:km_h-1",
                            "values": [
                                {"validTime": now.isoformat() + "/P1D", "value": 1}
                            ],
                        },
                    }
                },
            )
        if url.path == "/alerts/active":
            routes.append(dict(url.params))
            features = []
            if "point" in url.params:
                features = [
                    {
                        "properties": {
                            "event": "Gale Warning",
                            "status": "Actual",
                            "messageType": "Alert",
                            "sent": now.isoformat(),
                            "effective": (now + timedelta(hours=8)).isoformat(),
                            "expires": (now + timedelta(hours=9)).isoformat(),
                        }
                    }
                ]
            return httpx.Response(
                200,
                json={
                    "type": "FeatureCollection",
                    "features": features,
                    "updated": now.isoformat(),
                },
            )
        return httpx.Response(404)

    grid_ok = case in {"clean", "forecastZone"}
    zone_ok = case in {"clean", "forecastGridData"}
    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        early, late, *_ = run_once(db, cfg, p, client, lambda: now)
        assert routes == [{"point": p.key}] + (
            [{"zone": "PZZ535"}] if zone_ok else []
        ) + (["/gridpoints/TST/0,0"] if grid_ok else [])
        assert ("grid matches" in early.diagnostics) == grid_ok
        assert ("zone matches" in late.diagnostics) == zone_ok
        assert ("wind_knots" in early.worst) == grid_ok
        assert ("point duplicate fields" in early.diagnostics) == (case != "clean")
        assert "PRIVATE_MARKER" not in str(early.diagnostics)
        assert db.execute(
            "SELECT status FROM results ORDER BY start,end LIMIT 2"
        ).fetchall() == [("UNKNOWN",), ("BLOCKED",)]
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
