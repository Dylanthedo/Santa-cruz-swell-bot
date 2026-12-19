import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.hazards import alert_pages, covers
from swellbot.history import open_history
from swellbot.models import MarineForecast, Status
from swellbot.mop import samples
from swellbot.normalize import Observation, grid
from swellbot.providers import NWS, Point
from swellbot.service import run_once
from swellbot.verification import wave_pair

CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
NOW = datetime(2026, 1, 1, 13, tzinfo=UTC)
H = timedelta(hours=1)
POINT = Point(latitude=36.934, longitude=-122.034)
ROW = MarineForecast(
    source="NWS grid",
    product="grid",
    location=POINT.key,
    issued_at=NOW,
    retrieved_at=NOW,
    valid_from=NOW + H,
    valid_until=NOW + 10 * H,
    hazards=(),
    **CFG.limits.model_dump(),
)


def test_location_and_freshness() -> None:
    assert evaluate([ROW], NOW, CFG, location=POINT.key)[0].status == Status.FAVORABLE
    assert evaluate([ROW], NOW, CFG, location="different")[0].status == Status.UNKNOWN
    old = ROW.model_copy(update={"issued_at": NOW - H})
    assert (
        evaluate([old], NOW, CFG.model_copy(update={"grid_max_age_minutes": 45}))[
            0
        ].status
        == Status.UNKNOWN
    )
    assert (
        evaluate([ROW.model_copy(update={"hazards": None})], NOW, CFG)[0].status
        == Status.UNKNOWN
    )


@pytest.mark.parametrize("hour", [1, 7, 10])
def test_half_open(hour: int) -> None:
    warning = ROW.model_copy(
        update={
            "valid_from": NOW + hour * H,
            "valid_until": NOW + (hour + 1) * H,
            "hazards": ("Gale Warning",),
        }
    )
    first, second = evaluate([ROW, warning], NOW, CFG)[:2]
    assert (first.status == Status.BLOCKED) == (hour < 7)
    assert (second.status == Status.BLOCKED) == (hour < 10)


def test_isolate_layers() -> None:
    def layer(unit: str) -> dict:
        return {
            "uom": unit,
            "values": [
                {"value": None},
                {"value": -1, "validTime": NOW.isoformat() + "/PT2H"},
                {"value": 1, "validTime": NOW.isoformat() + "/PT1H"},
            ],
        }

    raw = json.dumps(
        {
            "properties": {
                "updateTime": NOW.isoformat(),
                "windSpeed": layer("bad"),
                "primarySwellHeight": layer("wmoUnit:m"),
                "windDirection": layer("wmoUnit:degree_(angle)"),
                "wavePeriod": layer("nwsUnit:s"),
            }
        }
    )
    errors: list[str] = []
    rows = grid(raw, NOW, location=POINT.key, findings=errors)
    assert len(rows) == 3 and all(
        r.location == POINT.key and r.wind_knots is None for r in rows
    )
    assert any(r.primary_swell_ft == pytest.approx(1 / 0.3048) for r in rows)
    assert {
        "windSpeed unsupported unit",
        "wavePeriod[0] null",
        "windDirection[1] invalid record",
    } <= set(errors)


def test_interval_coverage() -> None:
    assert covers([(NOW, NOW + 2 * H), (NOW + H, NOW + 3 * H)], NOW, NOW + 3 * H)
    assert not covers([(NOW, NOW + H), (NOW + 2 * H, NOW + 3 * H)], NOW, NOW + 3 * H)


def page(*features: dict) -> str:
    return json.dumps(
        {
            "updated": NOW.isoformat(),
            "type": "FeatureCollection",
            "features": [{"properties": p} for p in features],
        }
    )


ALERT = {
    "id": "initial",
    "status": "Actual",
    "event": "Gale Warning",
    "sent": (NOW - H).isoformat(),
    "effective": NOW.isoformat(),
    "expires": (NOW + 4 * H).isoformat(),
    "messageType": "Alert",
}


@pytest.mark.parametrize("kind", ["Update", "Cancel"])
def test_cap_references(kind: str) -> None:
    new = ALERT | {
        "id": "later",
        "messageType": kind,
        "sent": NOW.isoformat(),
        "references": [{"identifier": "initial"}],
    }
    rows, bad = alert_pages(
        [(page(ALERT), NOW, "alerts"), (page(new), NOW, "alerts:1")], POINT.key, NOW
    )
    assert not bad and len(rows) == int(kind == "Update")
    assert all(row.issued_at == NOW for row in rows)


def test_expired_and_wrong_zone() -> None:
    assert alert_pages([(page(ALERT), NOW, "zone_alerts")], POINT.key, NOW) == (
        [],
        True,
    )
    assert alert_pages([(page(ALERT), NOW, "alerts")], POINT.key, NOW + 5 * H) == (
        [],
        True,
    )


@pytest.mark.parametrize("trusted", [True, False])
def test_pages_and_timestamps(tmp_path: Path, trusted: bool) -> None:
    def send(request: httpx.Request) -> httpx.Response:
        url = request.url
        assert url.host != "example.invalid"
        if url.path == "/alerts/active":
            if "cursor" in url.params:
                return httpx.Response(200, text=page(ALERT))
            base = NWS if trusted else "https://example.invalid"
            return httpx.Response(
                200,
                json=json.loads(page())
                | {
                    "pagination": {
                        "next": base + "/alerts/active?point=" + POINT.key + "&cursor=2"
                    }
                },
            )
        if url.path.startswith("/points/"):
            return httpx.Response(
                200,
                json={
                    "geometry": {
                        "type": "Point",
                        "coordinates": [POINT.longitude, POINT.latitude],
                    },
                    "properties": {"forecastGridData": NWS + "/gridpoints/MTR/91,65"},
                },
            )
        if url.path.startswith("/gridpoints/"):
            return httpx.Response(
                200, json={"properties": {"gridId": "MTR", "gridX": 92, "gridY": 65}}
            )
        return httpx.Response(404)

    ticks = iter(NOW + timedelta(seconds=i) for i in range(20))
    with (
        closing(open_history(tmp_path / "test.db")) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        result = run_once(db, CFG, POINT, client, lambda: next(ticks))[0]
        assert result.status == (Status.BLOCKED if trusted else Status.UNKNOWN)
        assert "grid mismatch" in result.diagnostics
        assert ("alerts pagination" in result.diagnostics) != trusted
        raw = db.execute("SELECT products FROM runs").fetchone()[0]
        times = json.loads(json.loads(raw)["normalized_retrieved"])
        assert times["point"] != times["grid"]


def test_wave_pair_requires_comparability() -> None:
    obs = Observation(
        source="NDBC 46269",
        observed_at=NOW + H,
        retrieved_at=NOW + 2 * H,
        wind_knots=None,
        gust_knots=None,
        wave_ft=ROW.wave_ft,
    )
    pair = wave_pair(ROW, obs)
    assert pair and pair.error_ft == 0 and pair.lead_seconds == 3600
    assert wave_pair(ROW, obs.model_copy(update={"source": "NDBC 46236"})) is None
    assert wave_pair(ROW.model_copy(update={"retrieved_at": NOW + H}), obs) is None
    assert wave_pair(ROW.model_copy(update={"valid_until": NOW + H}), obs) is None


def mop_fixture() -> tuple[str, str]:
    metadata = 'String title "SC150"; String date_created "1970-01-01T00:00Z"; String time_coverage_start "1970-01-01T00:00Z"; String time_coverage_end "1970-01-02T00:00Z";'
    for key, unit in {
        "waveTime": "seconds since 1970-01-01 00:00:00 UTC",
        "waveTimeBounds": "seconds since 1970-01-01 00:00:00 UTC",
        "waveHs": "meter",
        "waveDp": "degreeT",
        "waveTp": "second",
        "metaWaterDepth": "meter",
    }.items():
        metadata += f'{key} {{ String units "{unit}"; }} '
    data = """SC150_forecast.nc;
metaLatitude, 36.94408
metaLongitude, -122.02505
metaWaterDepth, 15.03
waveTime[2]
1800,12600
waveTimeBounds[2][2]
[0], 0, 3600
[1], 10800, 14400
waveFlagPrimary[2]
1,4
waveHs[2]
0.3048,-999.99
waveTp[2]
1,1
waveDp[2]
360,360"""
    return metadata, data


def test_mop_shape_and_qc() -> None:
    metadata, data = mop_fixture()
    (row,) = samples(metadata, data, NOW)
    assert (
        row.wave_ft == 1
        and row.location == "SC150"
        and row.valid_until - row.valid_from == H
    )
    with pytest.raises(ValueError):
        samples(metadata, data.replace("15.03", "20"), NOW)


@pytest.mark.parametrize("case", ["empty", "overlap", "future", "zone", "partial"])
def test_live_gate_with_full_measurements(tmp_path: Path, case: str) -> None:
    from swellbot.normalize import FIELDS

    spans = [{"validTime": NOW.isoformat() + "/P8D", "value": []}]
    if case == "overlap":
        spans.append(
            {
                "validTime": NOW.isoformat() + "/PT3H",
                "value": [{"phenomenon": "GL", "significance": "W"}],
            }
        )

    def send(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.path.startswith("/points/"):
            return httpx.Response(
                200,
                json={
                    "geometry": {
                        "type": "Point",
                        "coordinates": [POINT.longitude, POINT.latitude],
                    },
                    "properties": {
                        "forecastZone": NWS + "/zones/forecast/PZZ535",
                        "forecastGridData": NWS + "/gridpoints/MTR/91,65",
                    },
                },
            )
        if url.path.startswith("/gridpoints/"):
            props = {
                "gridId": "MTR",
                "gridX": 91,
                "gridY": 65,
                "updateTime": (
                    NOW + (H if case == "future" else timedelta())
                ).isoformat(),
                "hazards": {"values": spans},
            }
            for key, (field, unit, divisor) in FIELDS.items():
                if field in CFG.limits.model_dump():
                    props[key] = {
                        "uom": unit,
                        "values": [
                            {
                                "validTime": NOW.isoformat() + "/P8D",
                                "value": getattr(CFG.limits, field) * divisor,
                            }
                        ],
                    }
            if case == "partial":
                props.pop("visibility")
            return httpx.Response(200, json={"properties": props})
        if url.path == "/alerts/active":
            if case == "zone" and url.params.get("zone") == "PZZ535":
                return httpx.Response(
                    200, text=page(ALERT | {"geocode": {"UGC": ["PZZ535"]}})
                )
            return httpx.Response(200, text=page())
        return httpx.Response(404)

    with (
        closing(open_history(tmp_path / "gate.sqlite")) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        results = run_once(db, CFG, POINT, client, lambda: NOW)
        assert len(results) == 14 and db.execute(
            "SELECT count(*) FROM outbox"
        ).fetchone() == (0,)
        assert all(r.status == Status.UNKNOWN for r in results[2:])
        first = results[0]
        assert first.status == (
            Status.BLOCKED if case in {"overlap", "zone"} else Status.UNKNOWN
        )
        if case == "partial":
            assert (
                "missing visibility_nm" in first.reasons and "wind_knots" in first.worst
            )
        if case == "empty":
            assert len(first.worst) == 5 and "missing hazards" in first.reasons
        if case in {"overlap", "future"}:
            assert "no listed event" not in str(first.grid_hazard_check)


def alert_run(payload: dict) -> tuple[list[Status], tuple[str, ...]]:
    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/alerts"):
            assert "cursor" not in request.url.params
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        results = run_once(db, CFG, POINT, client, lambda: NOW)
        return [row.status for row in results], results[0].diagnostics


@pytest.mark.parametrize("kind", ["Cancel", "Update"])
@pytest.mark.parametrize("reverse", [False, True])
def test_mixed_references_preserve_block(kind: str, reverse: bool) -> None:
    refs = [{"identifier": "initial"}, {}]
    if reverse:
        refs.reverse()
    # The replacement itself does not overlap either window.
    later = ALERT | {
        "messageType": kind,
        "id": "replacement",
        "sent": NOW.isoformat(),
        "references": refs,
        "effective": (NOW + 12 * H).isoformat(),
        "expires": (NOW + 13 * H).isoformat(),
    }
    raw = page(ALERT, later)
    states, diagnostics = alert_run(json.loads(raw))
    assert states[:2] == [Status.BLOCKED, Status.BLOCKED]
    assert "alerts incomplete lifecycle" in diagnostics
    rows, bad = alert_pages([(raw, NOW, "alerts")], POINT.key, NOW)
    assert bad and any(r.issued_at == NOW - H for r in rows)


@pytest.mark.parametrize("bad", ["", " ", 1, None, "later"])
def test_invalid_identifier_cannot_cancel(bad: object) -> None:
    later = ALERT | {
        "messageType": "Cancel",
        "id": "later",
        "sent": NOW.isoformat(),
        "references": [{"identifier": "initial"}, {"identifier": bad}],
    }
    rows, incomplete = alert_pages(
        [(page(ALERT, later), NOW, "alerts")], POINT.key, NOW
    )
    assert incomplete and len(rows) == 1


@pytest.mark.parametrize(
    "path,extra",
    [
        ("/alerts/active", "&status=Test"),
        ("/alerts/active", "&event=Gale"),
        ("/alerts/active", "&zone=PZZ535"),
        ("/alerts/active", "&point=" + POINT.key),
        ("/alerts/active", "&point="),
        ("/alerts/active", "&cursor=3"),
        ("/alerts/active", "&active=false"),
        ("/alerts", ""),
        ("/alerts", "&active=false"),
    ],
)
def test_changed_pagination_keeps_first_warning(path: str, extra: str) -> None:
    payload = json.loads(page(ALERT))
    payload["pagination"] = {"next": f"{NWS}{path}?point={POINT.key}&cursor=2{extra}"}
    states, diagnostics = alert_run(payload)
    assert states[0] == Status.BLOCKED
    assert "alerts pagination" in diagnostics


def mop_three(middle: tuple[int, int]) -> tuple[str, str]:
    meta, data = mop_fixture()
    left, right = middle
    arrays = (
        data.split("waveTime[")[0]
        + f"""waveTime[3]
1800,{(left + right) // 2},23400
waveTimeBounds[3][2]
[0], 0, 3600
[1], {left}, {right}
[2], 21600, 25200
waveFlagPrimary[3]
1,1,1
waveHs[3]
1,1,1
waveTp[3]
1,1,1
waveDp[3]
1,1,1"""
    )
    return meta, arrays


@pytest.mark.parametrize(
    "bounds",
    [
        (93600, 97200),
        (32400, 36000),
        (1800, 5400),
        (0, 3600),
        (14400, 10800),
        (3600, 3600),
    ],
)
def test_invalid_middle_cell(bounds: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        samples(*mop_three(bounds), NOW)


@pytest.mark.parametrize(
    "before,after",
    [
        ("waveTime[3]", "waveTime[4]"),
        ("waveTimeBounds[3][2]", "waveTimeBounds[3][1]"),
        ("waveHs[3]", "waveHs[2]"),
        ("waveTp[3]\n1,1,1", "waveTp[3]\n1,1"),
    ],
)
def test_mop_dimensions(before: str, after: str) -> None:
    meta, data = mop_three((10800, 14400))
    with pytest.raises(ValueError):
        samples(meta, data.replace(before, after), NOW)


def test_mop_retains_real_gaps() -> None:
    rows = samples(*mop_three((10800, 14400)), NOW)
    assert len(rows) == 3
    assert rows[1].valid_from - rows[0].valid_until == 2 * H


def replacement(*refs: dict, kind: str = "Cancel") -> dict:
    return ALERT | {
        "id": "next",
        "messageType": kind,
        "sent": NOW.isoformat(),
        "references": list(refs),
    }


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "delta, sender, valid",
    [(1, "source", True), (2, "source", False), (1, "other", False)],
)
def test_cap_identity_across_pages(
    reverse: bool, delta: int, sender: str, valid: bool
) -> None:
    original = ALERT | {"sender": "source"}
    cancel = replacement(
        {
            "identifier": "initial",
            "sent": (NOW - delta * H).isoformat(),
            "sender": sender,
        }
    )
    pages = [(page(original), NOW, "alerts"), (page(cancel), NOW, "alerts:1")]
    if reverse:
        pages.reverse()
    rows, incomplete = alert_pages(pages, POINT.key, NOW)
    assert incomplete is not valid
    assert len(rows) == int(not valid)
    states, diagnostics = alert_run(json.loads(page(original, cancel)))
    assert states[:2] == [Status.UNKNOWN if valid else Status.BLOCKED] * 2
    assert ("alerts checked, no known active hazard" in diagnostics) == valid


@pytest.mark.parametrize(
    "change",
    [
        {"sent": (NOW - 2 * H).isoformat()},
        {"sender": "different"},
        {"event": "Storm Warning"},
    ],
)
def test_ambiguous_cap_id_keeps_both_warnings(change: dict) -> None:
    cancel = replacement({"identifier": "initial", "sent": ALERT["sent"]})
    rows, bad = alert_pages(
        [(page(ALERT, cancel), NOW, "alerts"), (page(ALERT | change), NOW, "alerts:1")],
        POINT.key,
        NOW,
    )
    assert bad and len(rows) == 2


def test_unconfirmed_update_is_positive_but_cannot_replace() -> None:
    second = ALERT | {"id": "second"}
    update = replacement(
        {"identifier": "initial"},
        {"identifier": "second", "sent": (NOW - 2 * H).isoformat()},
        kind="Update",
    ) | {"event": "Storm Warning"}
    rows, bad = alert_pages(
        [(page(ALERT, second, update), NOW, "alerts")], POINT.key, NOW
    )
    assert bad and len(rows) == 3
    assert ("Storm Warning",) in [r.hazards for r in rows]


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("valid", "pairing unverified"),
        ("metadata", "missing metadata"),
        ("data", "missing forecast data"),
        ("bounds", "pairing rejected"),
        ("future", "pairing rejected"),
    ],
)
def test_mop_evidence_archive(case: str, diagnostic: str) -> None:
    metadata, data = mop_fixture()
    if case == "bounds":
        metadata = metadata.replace("1970-01-02T00:00Z", "1970-01-01T01:00Z")
    if case == "future":
        metadata = metadata.replace("1970-01-01T00:00Z", "2099-01-01T00:00Z", 1)

    def send(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith(".das") and case != "metadata":
            return httpx.Response(200, text=metadata)
        if req.url.path.endswith(".ascii") and case != "data":
            return httpx.Response(200, text=data)
        if req.url.path == "/alerts/active":
            return httpx.Response(200, text=page(ALERT))
        return httpx.Response(404)

    ticks = iter(NOW + timedelta(seconds=i) for i in range(20))
    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        rows = run_once(db, CFG, POINT, client, lambda: next(ticks))
        assert all(row.status == Status.BLOCKED for row in rows[:2])
        assert all("wave_ft" not in row.worst for row in rows)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
        stored = json.loads(
            db.execute("SELECT details FROM results LIMIT 1").fetchone()[0]
        )
        assert any(diagnostic in d for d in stored["diagnostics"])
        products = json.loads(db.execute("SELECT products FROM runs").fetchone()[0])
        if case != "data":
            assert products["mop"] == data
        if case != "metadata":
            assert products["mop_metadata"] == metadata
        if case == "valid":
            (sample,) = json.loads(products["normalized_mop"])
            assert (
                sample["pairing"] == "unverified context only"
                and "issued_at" not in sample
            )
            assert sample["metadata_retrieved_at"] != sample["retrieved_at"]
        else:
            assert "normalized_mop" not in products


@pytest.mark.parametrize(
    "hours,expected",
    [
        ([(0, 2), (4, 9)], [(4, 2, 2), (7, 2, 2)]),
        ([(1, 5)], [(4, 2, 1), (4, 5, 4)]),
        ([(6, 9)], [(0, 6, 6), (3, 6, 6)]),
        ([(-1, 2), (2, 6), (6, 10)], [(6, 0, 0), (9, 0, 0)]),
        ([(3, 5), (1, 4), (2, 3)], [(4, 2, 1), (4, 5, 4)]),
        ([(-4, 0), (9, 11)], [(0, 6, 6), (0, 9, 9)]),
    ],
)
def test_sc150_union(
    hours: list[tuple[int, int]], expected: list[tuple[int, int, int]]
) -> None:
    from swellbot.mop import sample_coverage

    start = NOW + H
    spans = [(start + a * H, start + b * H) for a, b in hours]
    for length, counts in zip((6, 9), expected, strict=True):
        totals = sample_coverage(start, start + length * H, spans)
        assert totals == tuple(n * H for n in counts)
        assert totals[0] + totals[1] == length * H


@pytest.mark.parametrize("case", ["available", "stale metadata", "missing", "rejected"])
def test_sc150_window_diagnostics(case: str) -> None:
    _check_sc150(case)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "field",
    [
        "metaLatitude",
        "metaLongitude",
        "metaWaterDepth",
        "title",
        "date_created",
        "time_coverage_start",
        "time_coverage_end",
        "units",
        "block",
        "dataset",
        "near",
        "scope",
    ],
)
def test_ambiguous_sc150(field: str, reverse: bool) -> None:
    _check_sc150("rejected", field, reverse)


def _check_sc150(case: str, field: str = "", reverse: bool = False) -> None:
    from swellbot.mop import COVERAGE_LABEL

    now = datetime(2026, 3, 8, 12, tzinfo=UTC)
    start = now + H
    meta, template = mop_fixture()
    created = now - 24 * H if case == "stale metadata" else now
    meta = (
        meta.replace("1970-01-01T00:00Z", created.isoformat(), 1)
        .replace("1970-01-01T00:00Z", now.isoformat())
        .replace("1970-01-02T00:00Z", (now + 24 * H).isoformat())
    )
    bounds = [(0, 2), (2, 4), (4, 6), (6, 8)]

    def epoch(offset: int) -> int:
        return int((start + offset * H).timestamp())

    values = (
        template.split("waveTime[")[0]
        + "waveTime[4]\n"
        + ",".join(str(epoch(a)) for a, _ in bounds)
        + "\nwaveTimeBounds[4][2]\n"
    )
    values += "".join(
        f"[{i}], {epoch(a)}, {epoch(b)}\n" for i, (a, b) in enumerate(bounds)
    )
    values += "waveFlagPrimary[4]\n1,4,1,1\nwaveHs[4]\n1,1,1,1\nwaveTp[4]\n1,1,1,1\nwaveDp[4]\n1,1,1,1"

    def pair(good: str, bad: str) -> str:
        return "\n".join([bad, good] if reverse else [good, bad])

    if field.startswith("meta"):
        line = next(
            line for line in values.splitlines() if line.startswith(field + ",")
        )
        values = values.replace(line, pair(line, field + ", 99"))
    elif field == "dataset":
        values = values.replace("SC150_forecast.nc;", "XSC150_forecast.nc;")
    elif field == "near":
        meta = meta.replace('"SC150"', '"SC1500"')
    elif field == "units":
        good = 'String units "meter";'
        meta = meta.replace(good, pair(good, 'String units "feet";'), 1)
    elif field == "block":
        good = 'waveHs { String units "meter"; }'
        meta = meta.replace(good, pair(good, 'waveHs { String units "feet"; }'))
    elif field == "scope":
        meta = meta.replace('String title "SC150";', 'other { String title "SC150"; }')
    elif field:
        good = next(
            part.strip() + ";"
            for part in meta.split(";")
            if part.strip().startswith("String " + field + " ")
        )
        meta = meta.replace(good, pair(good, "String " + field + ' "PRIVATE_MARKER";'))
    elif case == "rejected":
        values = "invalid"
    meta += ' unrelated { String units "meter"; }'

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".das"):
            return httpx.Response(200, text=meta)
        if request.url.path.endswith(".ascii") and case != "missing":
            return httpx.Response(200, text=values)
        if request.url.path == "/alerts/active":
            alert = ALERT | {
                "sent": now.isoformat(),
                "effective": (start + 7 * H).isoformat(),
                "expires": (start + 8 * H).isoformat(),
            }
            return httpx.Response(
                200, json=json.loads(page(alert)) | {"updated": now.isoformat()}
            )
        return httpx.Response(404)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: now)
        assert early.start == late.start == start
        assert early.status == Status.UNKNOWN and late.status == Status.BLOCKED
        assert not early.worst and not late.worst
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)
        assert "SC150" not in db.execute("SELECT records FROM runs").fetchone()[0]
        if field:
            products = json.loads(db.execute("SELECT products FROM runs").fetchone()[0])
            assert products["mop"] == values and products["mop_metadata"] == meta
            assert "normalized_mop" not in products
            assert {"mop", "mop_metadata"} <= json.loads(
                products["normalized_retrieved"]
            ).keys()
            assert "PRIVATE_MARKER" not in str(late.diagnostics)
        for result, length, covered in [(early, 6, 4), (late, 9, 6)]:
            if case in {"missing", "rejected"}:
                covered = 0
            stored = json.loads(
                db.execute(
                    "SELECT details FROM results WHERE window=?", (result.window,)
                ).fetchone()[0]
            )
            expected = f"{COVERAGE_LABEL} {result.window} | {case} | covered {covered * H} | uncovered {(length - covered) * H} | largest gap {(2 if covered else length) * H}"
            assert expected in stored["diagnostics"]


def test_sc150_diagnostic_preserves_nonexistent_window() -> None:
    from swellbot.config import Window

    now = datetime(2026, 3, 8, 8, tzinfo=UTC)
    cfg = CFG.model_copy(update={"windows": (Window(start=2, end=3),)})
    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(404))
        ) as client,
    ):
        result = run_once(db, cfg, POINT, client, lambda: now)[0]
        assert result.status == Status.UNKNOWN
        assert "invalid elapsed window" in result.diagnostics[-1]


def test_sc150_scoped_attributes() -> None:
    meta, data = mop_fixture()
    globals_, variables = meta.split("waveTime {", 1)
    wrapped = (
        "Attributes { NC_GLOBAL { "
        + globals_
        + ' String description "other {units; }"; } waveTime {'
        + variables
        + ' other { String title "unrelated"; String units "meter"; } }'
    )
    assert len(samples(wrapped, "Dataset {\n} " + data, NOW)) == 1
    with pytest.raises(ValueError):
        samples(wrapped.replace('"SC150"', '"SC150 SC151"'), data, NOW)
