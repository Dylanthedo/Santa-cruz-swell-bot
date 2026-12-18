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


@pytest.mark.parametrize("case", ["spanning", "future", "absent", "expired"])
def test_pacific_window_dates(
    case: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from contextlib import closing
    from datetime import UTC, datetime, timedelta

    import httpx

    from swellbot import service
    from swellbot.archive import readonly
    from swellbot.config import Settings
    from swellbot.dashboard import render
    from swellbot.report import latest

    now = datetime(2026, 3, 7, 13, tzinfo=UTC)
    first = date(2026, 3, 7)
    last = date(2026, 3, 8)
    candidate = area(V).model_copy(
        update={"observed_on": last if case == "future" else first, "expires_on": last}
    )
    if case == "expired":
        candidate = area(V)
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml").model_copy(
        update={"candidate_area": None if case == "absent" else candidate}
    )

    def send(request: httpx.Request) -> httpx.Response:
        if "point" in request.url.params:
            event = {
                "event": "Gale Warning",
                "status": "Actual",
                "messageType": "Alert",
                "sent": now.isoformat(),
                "effective": (now + timedelta(hours=55)).isoformat(),
                "expires": (now + timedelta(hours=56)).isoformat(),
            }
            return httpx.Response(
                200,
                json={
                    "type": "FeatureCollection",
                    "updated": now.isoformat(),
                    "features": [{"properties": event}],
                },
            )
        return httpx.Response(404)

    path = tmp_path / "history.db"
    client = httpx.Client(transport=httpx.MockTransport(send))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    run = service.run_once
    monkeypatch.setattr(
        service, "run_once", lambda *args: run(*args, clock=lambda: now)
    )
    service.monitor(path, cfg, point(2, 0.5), False)
    console = capsys.readouterr().out
    with closing(readonly(path)) as db:
        snapshot = latest(db)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
    assert [
        i for i, (_, status, _) in enumerate(snapshot.windows) if status == "BLOCKED"
    ] == [5]
    assert all(status in {"UNKNOWN", "BLOCKED"} for _, status, _ in snapshot.windows)
    assert len(snapshot.windows) == 14
    for i, (_, _, lines) in enumerate(snapshot.windows):
        expected = {
            "absent": "Area dates unavailable (no candidate area)",
            "expired": "Area evidence expired at poll",
            "future": "Area dates unverified (future observation at poll)",
            "spanning": "Area dates within range (dates only)"
            if i < 4
            else "Area evidence expired for target date",
        }[case]
        assert expected in lines and expected not in snapshot.diagnostics
        assert expected in console.splitlines()[i + 1]
        assert expected in snapshot.text() and expected in render(snapshot)
    if case == "spanning":
        assert "candidate area outside" in snapshot.diagnostics
        assert render(snapshot).count("Area evidence expired for target date") == 10


def test_legacy_window_date_check(tmp_path: Path) -> None:
    import json
    from contextlib import closing
    from datetime import UTC, datetime

    from swellbot.config import Settings
    from swellbot.dashboard import render
    from swellbot.evaluate import evaluate
    from swellbot.history import open_history, save
    from swellbot.report import latest

    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    now = datetime(2026, 1, 1, 13, tzinfo=UTC)
    with closing(open_history(tmp_path / "legacy.db")) as db:
        result = evaluate([], now, cfg)[0]
        save(db, "synthetic", now, cfg, {}, [], [], [result])
        raw = json.loads(db.execute("SELECT details FROM results").fetchone()[0])
        del raw["area_date_check"]
        db.execute("UPDATE results SET details=?", (json.dumps(raw),))
        snapshot = latest(db)
        assert "Area target-date check not recorded" in snapshot.text()
        assert "Area target-date check not recorded" in render(snapshot)
