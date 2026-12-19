import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.archive import readonly
from swellbot.config import Settings
from swellbot.history import open_history, save
from swellbot.models import MarineForecast
from swellbot.normalize import Observation
from swellbot.providers import NWS
from swellbot.verification import accuracy


@pytest.mark.parametrize(
    ("offset", "station", "expected"),
    [(1, "46269", True), (2, "46269", False), (1, "46236", False), (0, "46269", False)],
)
def test_accuracy(tmp_path: Path, offset: int, station: str, expected: bool) -> None:
    path = tmp_path / "archive.db"
    start = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        wave_ft=1,
        issued_at=start,
        retrieved_at=start,
        valid_from=start,
        valid_until=start + 2 * h,
    )
    obs = Observation(
        source="NDBC " + station,
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=start + offset * h,
        retrieved_at=start + 3 * h,
    )
    products = benchmark_products()
    with closing(open_history(path)) as db:
        assert "Insufficient" in accuracy(db)
        for n in (0, 1):
            save(db, key, start + timedelta(minutes=n), cfg, products, [row], [], [])
        save(
            db,
            key,
            start + 3 * h,
            cfg,
            {"normalized_point_buoy": obs.model_dump_json()},
            [],
            [],
            [],
        )
    with closing(readonly(path)) as db:
        assert (
            "n=1 | bias -1.00 | MAE 1.00" if expected else "Insufficient"
        ) in accuracy(db)


def benchmark_products() -> dict[str, str]:
    return {
        "point": json.dumps(
            {
                "geometry": {"type": "Point", "coordinates": [-122.034, 36.934]},
                "properties": {
                    "forecastZone": NWS + "/zones/forecast/PZZ535",
                    "forecastGridData": NWS + "/gridpoints/MTR/91,65",
                },
            }
        ),
        "grid": json.dumps({"properties": {"gridId": "MTR", "gridX": 91, "gridY": 65}}),
    }


@pytest.mark.parametrize(
    "case",
    [
        "missing zone",
        "wrong zone",
        "missing grid",
        "wrong grid",
        "flag",
        "late",
        "forecast conflict",
        "observation conflict",
    ],
)
def test_reject_unverifiable_archive(case: str) -> None:
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    key = "36.934,-122.034"
    t = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        wave_ft=1,
        issued_at=t,
        retrieved_at=t + h if case == "late" else t,
        valid_from=t,
        valid_until=t + 2 * h,
    )
    obs = Observation(
        source="NDBC 46269",
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=t + h,
        retrieved_at=t + 2 * h,
    )
    products = benchmark_products()
    if case == "missing zone":
        products.pop("point")
    if case == "wrong zone":
        products["point"] = products["point"].replace("PZZ535", "PZZ000")
    if case == "missing grid":
        products.pop("grid")
    if case == "wrong grid":
        products["grid"] = products["grid"].replace("91", "90")
    failures = ["unverified marine zone"] if case == "flag" else []
    with closing(open_history(Path(":memory:"))) as db:
        for i in range(2):
            save(
                db,
                key,
                t + h + timedelta(minutes=i),
                cfg,
                products,
                [row],
                failures,
                [],
            )
            if case == "forecast conflict":
                row = row.model_copy(update={"wave_ft": 2})
        for i in range(2):
            save(
                db,
                key,
                t + 2 * h + timedelta(minutes=i),
                cfg,
                {"normalized_point_buoy": obs.model_dump_json()},
                [],
                [],
                [],
            )
            if case == "observation conflict":
                obs = obs.model_copy(update={"wave_ft": 1})
        result = accuracy(db)
        assert "Insufficient" in result and "MAE" not in result
        assert {
            "late": "Late retrieval attempts=2",
            "observation conflict": "conflicting observation times=1",
            "forecast conflict": "conflicting forecast pairs=1",
        }.get(case, "geography/grid=2") in result


def test_diagnostic_funnel_is_private_and_read_only(tmp_path: Path) -> None:
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    path = tmp_path / "history.db"
    start = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        wave_ft=1,
        issued_at=start,
        retrieved_at=start,
        valid_from=start,
        valid_until=start + 2 * h,
    )
    obs = Observation(
        source="NDBC 46269",
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=start + h,
        retrieved_at=start + h,
    )
    with closing(open_history(path)) as db:
        assert "matched pairs=0" in accuracy(db)
        for i in range(2):
            save(
                db,
                key,
                start + timedelta(minutes=i),
                cfg,
                benchmark_products(),
                [row],
                [],
                [],
            )
        empty = accuracy(db)
        assert "Station runs missing=2" in empty and "MAE" not in empty
        assert "no aligned observation=2" in empty
        save(
            db,
            key,
            start + 2 * h,
            cfg,
            {"point": "PRIVATE_MARKER"},
            [row],
            ["point_buoy"],
            [],
        )
        for i in range(2):
            save(
                db,
                key,
                start + (3 + i) * h,
                cfg,
                {"normalized_point_buoy": obs.model_dump_json()},
                [],
                [],
                [],
            )
        db.execute(
            "UPDATE runs SET records=? WHERE id=1",
            (json.dumps([None, "PRIVATE_MARKER", [], row.model_dump(mode="json")]),),
        )
        db.execute("UPDATE runs SET records='PRIVATE_MARKER' WHERE id=2")
        db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        report = accuracy(db)
        assert db.total_changes == 0
    assert path.read_bytes() == before
    assert (
        "Eligible observations=1 | eligible forecast intervals=1 | matched pairs=1"
        in report
    )
    assert "Station runs missing=2 | rejected=1" in report
    assert "geography/grid=1" in report and "n=1 | bias -1.00 | MAE 1.00" in report
    assert key not in report and "PRIVATE_MARKER" not in report

    assert "invalid source or record=3" in report
    assert "Malformed archive runs=1" in report


@pytest.mark.parametrize(
    "column,payload",
    [
        ("products", "null"),
        ("failures", "[null]"),
        ("records", "{}"),
        ("records", None),
    ],
)
def test_bad_archive_container(column: str, payload: str | None) -> None:
    with closing(open_history(Path(":memory:"))) as db:
        db.execute(
            "INSERT INTO runs(location, products, failures, records) VALUES(?, '{}', '[]','[]')",
            ("36.934,-122.034",),
        )
        db.execute(f"UPDATE runs SET {column}=?", (payload,))
        db.execute("PRAGMA query_only=ON")
        report = accuracy(db)
        assert "Malformed archive runs=1" in report and "matched pairs=0" in report


@pytest.mark.parametrize(
    "field,value",
    [
        ("gridId", "XXX"),
        ("gridId", None),
        ("gridId", "missing"),
        ("gridX", "91"),
        ("gridY", "65"),
        ("gridX", 91.0),
        ("gridY", 65.0),
        ("gridX", True),
        ("gridY", False),
        ("gridX", None),
        ("gridY", None),
        ("gridX", "missing"),
        ("gridY", "missing"),
        ("gridX", 90),
        ("gridY", 66),
    ],
)
def test_archived_grid_identity(tmp_path: Path, field: str, value: object) -> None:
    bad = benchmark_products()
    grid = json.loads(bad["grid"])
    if value == "missing":
        del grid["properties"][field]
    else:
        grid["properties"][field] = value
    bad["grid"] = json.dumps(grid)
    assert_rejected_geography(tmp_path, bad)


@pytest.mark.parametrize(
    "field",
    [
        "geometry",
        "type",
        "coordinates",
        "properties",
        "forecastGridData",
        "forecastZone",
    ],
)
@pytest.mark.parametrize("order", ["first", "last", "same"])
def test_duplicate_point_member(tmp_path: Path, field: str, order: str) -> None:
    bad = benchmark_products()
    point = json.loads(bad["point"])
    parent = (
        point
        if field in point
        else point["geometry"]
        if field in point["geometry"]
        else point["properties"]
    )
    member = f'"{field}": {json.dumps(parent[field])}'
    other = member if order == "same" else f'"{field}": null'
    pair = [member, other] if order == "last" else [other, member]
    bad["point"] = bad["point"].replace(member, ", ".join(pair))
    assert_rejected_geography(tmp_path, bad)


def assert_rejected_geography(tmp_path: Path, bad: dict[str, str]) -> None:
    path = tmp_path / "history.db"
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    key = "36.934,-122.034"
    t = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        wave_ft=1,
        issued_at=t,
        retrieved_at=t,
        valid_from=t,
        valid_until=t + 2 * h,
    )
    obs = Observation(
        source="NDBC 46269",
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=t + h,
        retrieved_at=t + h,
    )
    with closing(open_history(path)) as db:
        for i in range(2):
            save(
                db,
                key,
                t + timedelta(minutes=i),
                cfg,
                bad,
                [row.model_copy(update={"wave_ft": 4 + i})],
                [],
                [],
            )
        save(
            db,
            key,
            t + h,
            cfg,
            {"normalized_point_buoy": obs.model_dump_json()},
            [],
            [],
            [],
        )
    for valid in (False, True):
        if valid:
            with closing(open_history(path)) as db:
                save(db, key, t + 2 * h, cfg, benchmark_products(), [row], [], [])
        before = path.read_bytes()
        with closing(readonly(path)) as db:
            report = accuracy(db)
            assert db.total_changes == 0
        assert path.read_bytes() == before
        assert (
            "geography/grid=2" in report and key not in report and "MTR" not in report
        )
        if valid:
            assert "eligible forecast intervals=1 | matched pairs=1" in report
            assert "0–24 h | n=1 | bias -1.00 | MAE 1.00" in report
        else:
            assert "eligible forecast intervals=0 | matched pairs=0" in report
            assert "MAE" not in report and "bias" not in report


@pytest.mark.parametrize("bad", [True, False])
def test_buoy_ingestion_alignment(tmp_path: Path, bad: bool) -> None:
    import httpx

    from swellbot.providers import Point
    from swellbot.service import run_once

    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    point = Point(latitude=36.934, longitude=-122.034)
    now = datetime(2026, 3, 4, 13, tzinfo=UTC)
    h = timedelta(hours=1)
    raw = "#YY MM DD hh mm WDIR WSPD GST WVHT DPD\n#yr mo dy hr mn degT m/s m/s m sec\n2026 03 04 13 00 180 1 2 0.6096 5"
    forecast = MarineForecast(
        source="NWS grid",
        product="grid",
        location=point.key,
        wave_ft=1,
        issued_at=now - h,
        retrieved_at=now - h,
        valid_from=now - h,
        valid_until=now + h,
    )

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".txt"):
            shifted = bad and request.url.path.endswith("/46269.txt")
            return httpx.Response(
                200, text=raw.replace(" 1 2 ", " 2 ") if shifted else raw
            )
        if request.url.path == "/alerts/active":
            alert = {
                "event": "Gale Warning",
                "status": "Actual",
                "messageType": "Alert",
                "sent": now.isoformat(),
                "effective": (now + 8 * h).isoformat(),
                "expires": (now + 9 * h).isoformat(),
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

    path = tmp_path / "obs.db"
    with (
        closing(open_history(path)) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        save(db, point.key, now - h, cfg, benchmark_products(), [forecast], [], [])
        early, late, *_ = run_once(db, cfg, point, client, lambda: now)
        assert early.status == "UNKNOWN" and late.status == "BLOCKED"
        products = json.loads(
            db.execute("SELECT products FROM runs WHERE id=2").fetchone()[0]
        )
        assert "normalized_ndbc" in products and "normalized_cdip" in products
        assert ("normalized_point_buoy" in products) == (not bad)
        assert ("point_buoy" in late.diagnostics) == bad
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
    with closing(readonly(path)) as db:
        report = accuracy(db)
        assert ("matched pairs=0" if bad else "n=1 | bias -1.00 | MAE 1.00") in report


@pytest.mark.parametrize("product", ["grid", "point_buoy"])
@pytest.mark.parametrize(
    "case",
    [
        "after",
        "naive",
        "invalid",
        "missing",
        "mismatch",
        "bad_map",
        "equal",
        "offset",
        "legacy",
        "mixed",
    ],
)
def test_receipt_order(tmp_path: Path, product: str, case: str) -> None:
    from datetime import timezone

    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    path = tmp_path / "history.db"
    t = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        issued_at=t,
        retrieved_at=t,
        valid_from=t,
        valid_until=t + 2 * h,
        wave_ft=1,
    )
    obs = Observation(
        source="NDBC 46269",
        observed_at=t + h,
        retrieved_at=t + h,
        wind_knots=None,
        gust_knots=None,
        wave_ft=2,
    )
    valid = case in {"equal", "offset", "legacy"}
    with closing(open_history(path)) as db:
        for index, name in enumerate(("grid", "point_buoy")):
            receipt = t + index * h
            data = (
                benchmark_products()
                if name == "grid"
                else {"normalized_point_buoy": obs.model_dump_json()}
            )
            rows = [row] if name == "grid" else []
            if product == name and case != "legacy":
                stamp = receipt + h if case == "mismatch" else receipt
                data["normalized_retrieved"] = (
                    json.dumps({name: stamp.astimezone(timezone(-8 * h)).isoformat()})
                    if case != "bad_map"
                    else "PRIVATE_MARKER"
                )
            save(db, key, receipt, cfg, data, rows, [], [])
        if case == "mixed":
            bad = (
                benchmark_products()
                if product == "grid"
                else {
                    "normalized_point_buoy": obs.model_copy(
                        update={"wave_ft": 7}
                    ).model_dump_json()
                }
            )
            bad["normalized_retrieved"] = json.dumps(
                {
                    product: t.isoformat()
                    if product == "point_buoy"
                    else (t + h).isoformat()
                }
            )
            save(
                db,
                key,
                t + 2 * h,
                cfg,
                bad,
                [row.model_copy(update={"wave_ft": 7})] if product == "grid" else [],
                [],
                [],
            )
        if case in {"after", "naive", "invalid", "missing", "offset", "legacy"}:
            receipt = t if product == "grid" else t + h
            value = {
                "after": (receipt - h / 2).isoformat(),
                "naive": receipt.replace(tzinfo=None).isoformat(),
                "invalid": "PRIVATE_MARKER",
                "missing": None,
                "offset": receipt.astimezone(timezone(-8 * h)).isoformat(),
                "legacy": (t + 3 * h).isoformat(),
            }[case]
            db.execute(
                "UPDATE runs SET at=? WHERE id=?",
                (value, 1 if product == "grid" else 2),
            )
            db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        report = accuracy(db)
        assert report == accuracy(db) and "PRIVATE_MARKER" not in report
        if valid or case == "mixed":
            assert (
                "matched pairs=1" in report and "n=1 | bias -1.00 | MAE 1.00" in report
            )
        else:
            assert (
                "matched pairs=0" in report
                and "Insufficient" in report
                and "MAE" not in report
            )
        assert (
            f"Receipt exclusions | forecasts={int(not valid and product == 'grid')} observations={int(not valid and product == 'point_buoy')}"
            in report
        )
    assert path.read_bytes() == before


@pytest.mark.parametrize("product", ["grid", "point_buoy"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("mapped", [False, True])
@pytest.mark.parametrize("mixed", [False, True])
def test_duplicate_normalized_receipt(
    tmp_path: Path, product: str, reverse: bool, mapped: bool, mixed: bool
) -> None:
    path = tmp_path / "receipts.db"
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    t = datetime(2026, 1, 1, tzinfo=UTC)
    h = timedelta(hours=1)
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        issued_at=t,
        retrieved_at=t,
        valid_from=t,
        valid_until=t + 2 * h,
        wave_ft=1,
    )
    obs = Observation(
        source="NDBC 46269",
        observed_at=t + h,
        retrieved_at=t + h,
        wind_knots=None,
        gust_knots=None,
        wave_ft=2,
    )
    bad = (
        (row if product == "grid" else obs)
        .model_copy(update={"wave_ft": 7})
        .model_dump_json()
    )
    extra = '"retrieved_at":"' + (t + 3 * h).isoformat() + '"'
    bad = bad[:-1] + "," + extra + "}" if reverse else "{" + extra + "," + bad[1:]
    products = benchmark_products()
    station = {
        "normalized_point_buoy": bad
        if product == "point_buoy"
        else obs.model_dump_json()
    }
    if mapped:
        products["normalized_retrieved"] = json.dumps({"grid": t.isoformat()})
        station["normalized_retrieved"] = json.dumps(
            {"point_buoy": (t + h).isoformat()}
        )
    with closing(open_history(path)) as db:
        save(db, key, t, cfg, products, [row], [], [])
        if product == "grid":
            records = "[" + bad + ("," + row.model_dump_json() if mixed else "") + "]"
            db.execute("UPDATE runs SET records=? WHERE id=1", (records,))
            db.commit()
        save(db, key, t + h, cfg, station, [], [], [])
        if product == "point_buoy" and mixed:
            save(
                db,
                key,
                t + 2 * h,
                cfg,
                station | {"normalized_point_buoy": obs.model_dump_json()},
                [],
                [],
                [],
            )
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        report = accuracy(db)
        assert report == accuracy(db)
        assert key not in report and "03:00" not in report
        assert f"matched pairs={int(mixed)}" in report
        assert (
            f"Receipt exclusions | forecasts={int(product == 'grid')} observations={int(product == 'point_buoy')}"
            in report
        )
        if mixed:
            assert "n=1 | bias -1.00 | MAE 1.00" in report
        else:
            assert "Insufficient" in report and "MAE" not in report
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "case",
    [
        "conflict",
        "offset",
        "naive",
        "null",
        "duplicate",
        "reverse",
        "field",
        "unit",
        "legacy",
        "valid",
    ],
)
@pytest.mark.parametrize("sibling", [False, True])
def test_wave_provenance(tmp_path: Path, case: str, sibling: bool) -> None:
    from datetime import timezone

    path = tmp_path / "wave.db"
    cfg = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
    t = datetime(2026, 1, 3, tzinfo=UTC)
    h = timedelta(hours=1)
    key = "36.934,-122.034"
    row = MarineForecast(
        source="NWS grid",
        product="grid",
        location=key,
        native_field="waveHeight",
        native_unit="wmoUnit:m",
        issued_at=t,
        retrieved_at=t,
        valid_from=t,
        valid_until=t + 2 * h,
        wave_ft=1,
    )
    obs = Observation(
        source="NDBC 46269",
        wave_ft=2,
        wind_knots=None,
        gust_knots=None,
        observed_at=t + h,
        retrieved_at=t + h,
    )
    products = benchmark_products()
    props = json.loads(products["grid"])["properties"]
    props["updateTime"] = t.isoformat()
    clean = products | {"grid": json.dumps({"properties": props})}
    copy = row
    if case == "conflict":
        copy = row.model_copy(update={"issued_at": t - 24 * h})
    elif case == "offset":
        props["updateTime"] = t.astimezone(timezone(-8 * h)).isoformat()
    elif case == "naive":
        props["updateTime"] = t.replace(tzinfo=None).isoformat()
    elif case == "null":
        props["updateTime"] = None
    elif case == "legacy":
        del props["updateTime"]
        copy = row.model_copy(update={"native_field": None, "native_unit": None})
    elif case in {"field", "unit"}:
        copy = row.model_copy(update={"native_" + case: "PRIVATE_MARKER"})
    raw = json.dumps({"properties": props})
    if case in {"duplicate", "reverse"}:
        good = '"updateTime": ' + json.dumps(t.isoformat())
        bad = '"updateTime": "PRIVATE_MARKER"'
        raw = raw.replace(
            good, ", ".join([good, bad] if case == "duplicate" else [bad, good])
        )
    valid = case in {"valid", "offset", "legacy"}
    if not valid:
        copy = copy.model_copy(update={"wave_ft": 9})
    with closing(open_history(path)) as db:
        save(db, key, t, cfg, products | {"grid": raw}, [copy], [], [])
        if sibling:
            save(db, key, t + h / 2, cfg, clean, [row, row], [], [])
        save(
            db,
            key,
            t + h,
            cfg,
            {"normalized_point_buoy": obs.model_dump_json()},
            [],
            [],
            [],
        )
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        report = accuracy(db)
        assert (
            report == accuracy(db)
            and "PRIVATE_MARKER" not in report
            and key not in report
        )
        assert f"matched pairs={int(valid or sibling)}" in report
        assert "24–48 h" not in report
        if valid or sibling:
            assert "0–24 h | n=1 | bias -1.00 | MAE 1.00" in report
        else:
            assert "Insufficient" in report and "MAE" not in report
        assert (
            f"Provenance records | excluded={int(not valid)} legacy={int(case == 'legacy')} verified={2 * int(sibling) + int(case in ('offset', 'valid'))}"
            in report
        )
    assert path.read_bytes() == before
