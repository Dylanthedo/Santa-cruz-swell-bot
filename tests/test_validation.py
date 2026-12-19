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


@pytest.mark.parametrize("kind", ["Cancel", "Update"])
@pytest.mark.parametrize("hour", [2, 8])
@pytest.mark.parametrize(
    "scope,valid",
    [
        ({}, False),
        ({"UGC": None}, False),
        ({"UGC": "XPZZ535"}, False),
        ({"UGC": "PZZ535"}, False),
        ({"UGC": {"PZZ535": True}}, False),
        ({"UGC": ["PZZ535", None]}, False),
        ({"UGC": ["PZZ535", "bad"]}, False),
        ({"UGC": ["PZZ000"]}, False),
        ({"UGC": ["PZZ535"]}, True),
        ({"UGC": ["PZZ000", "PZZ535"]}, True),
    ],
)
def test_zone_lifecycle_scope(kind: str, hour: int, scope: dict, valid: bool) -> None:
    original = ALERT | {
        "geocode": {"UGC": ["PZZ535"]},
        "effective": (NOW + hour * H).isoformat(),
        "expires": (NOW + (hour + 1) * H).isoformat(),
    }
    change = replacement({"identifier": "initial"}, kind=kind) | {
        "geocode": scope,
        "effective": original["effective"],
        "expires": original["expires"],
        "event": "Storm Warning",
    }

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/"):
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
        if request.url.params.get("zone") != "PZZ535":
            return httpx.Response(404)
        if "cursor" in request.url.params:
            return httpx.Response(200, text=page(change))
        payload = json.loads(page(original))
        payload["pagination"] = {"next": NWS + "/alerts/active?zone=PZZ535&cursor=2"}
        return httpx.Response(200, json=payload)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        results = run_once(db, CFG, POINT, client, lambda: NOW)
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        assert ("zone_alerts incomplete lifecycle" in json.loads(failures)) == (
            not valid
        )
        assert ("Gale Warning" in records) == (not valid)
        assert ("Storm Warning" in records) == (valid and kind == "Update")
        active = not valid or kind == "Update"
        assert [r.status for r in results[:2]] == [
            Status.BLOCKED if active and hour == 2 else Status.UNKNOWN,
            Status.BLOCKED if active else Status.UNKNOWN,
        ]
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


@pytest.mark.parametrize("kind", ["Cancel", "Update"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("hour", [2, 8])
@pytest.mark.parametrize(
    "invalid",
    [
        {"geocode": {"UGC": "XPZZ535"}},
        {"geocode": {}},
        {"geocode": None},
        {"sent": "invalid"},
        {"sent": (NOW + H).isoformat()},
        {"status": "Test"},
        {"messageType": "Unknown"},
    ],
)
def test_ambiguous_zone_operation_retains_warning(
    kind: str, reverse: bool, hour: int, invalid: dict
) -> None:
    scope = {"UGC": ["PZZ535"]}
    original = ALERT | {
        "geocode": scope,
        "effective": (NOW + hour * H).isoformat(),
        "expires": (NOW + (hour + 1) * H).isoformat(),
    }
    change = replacement({"identifier": "initial"}, kind=kind) | {
        "geocode": scope,
        "event": "Storm Warning",
    }
    copies = [change, change | invalid]
    if reverse:
        copies.reverse()
    rows, incomplete = alert_pages(
        [
            (page(original, copies[0]), NOW, "zone_alerts"),
            (page(copies[1]), NOW, "zone_alerts:1"),
        ],
        POINT.key,
        NOW,
    )
    assert incomplete
    assert ("Gale Warning",) in [row.hazards for row in rows]
    assert (("Storm Warning",) in [row.hazards for row in rows]) == (kind == "Update")
    early, late, *_ = evaluate(
        rows, NOW, CFG, ["incomplete lifecycle"], location=POINT.key
    )
    assert late.status == Status.BLOCKED and "Gale Warning" in late.reasons
    assert ("Gale Warning" in early.reasons) == (hour == 2)
    assert early.status == (
        Status.BLOCKED if hour == 2 or kind == "Update" else Status.UNKNOWN
    )


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "invalid",
    [
        {"event": "Unknown"},
        {"expires": "bad"},
        {"expires": NOW.isoformat()},
        {"effective": None},
        {"ends": (NOW - H).isoformat()},
    ],
)
def test_rejected_update_copy_cannot_retire_warning(
    reverse: bool, invalid: dict
) -> None:
    update = replacement({"identifier": "initial"}, kind="Update") | {
        "event": "Storm Warning"
    }
    copies = [update, update | invalid]
    if reverse:
        copies.reverse()
    rows, incomplete = alert_pages(
        [(page(ALERT, copies[0]), NOW, "alerts"), (page(copies[1]), NOW, "alerts:1")],
        POINT.key,
        NOW,
    )
    assert incomplete
    assert {row.hazards for row in rows} == {("Gale Warning",), ("Storm Warning",)}


@pytest.mark.parametrize("kind", ["Cancel", "Update"])
def test_identical_valid_zone_duplicates_can_replace(kind: str) -> None:
    zone = {"geocode": {"UGC": ["PZZ535"]}}
    change = (
        replacement({"identifier": "initial"}, kind=kind)
        | zone
        | {"event": "Storm Warning"}
    )
    rows, incomplete = alert_pages(
        [
            (page(ALERT | zone, change), NOW, "zone_alerts"),
            (page(change), NOW, "zone_alerts:1"),
        ],
        POINT.key,
        NOW,
    )
    assert not incomplete
    assert {row.hazards for row in rows} == (
        {("Storm Warning",)} if kind == "Update" else set()
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_rejected_predecessor_copy_invalidates_entire_reference_set(
    reverse: bool,
) -> None:
    second = ALERT | {"id": "second", "event": "Storm Warning"}
    copies = [second, second | {"sent": "invalid"}]
    if reverse:
        copies.reverse()
    cancel = replacement({"identifier": "initial"}, {"identifier": "second"})
    rows, incomplete = alert_pages(
        [
            (page(ALERT, copies[0], cancel), NOW, "alerts"),
            (page(copies[1]), NOW, "alerts:1"),
        ],
        POINT.key,
        NOW,
    )
    assert incomplete
    assert {row.hazards for row in rows} == {("Gale Warning",), ("Storm Warning",)}


def _two_pages(first: dict, second: dict, zone: bool) -> httpx.Client:
    query = "zone=PZZ535" if zone else "point=" + POINT.key
    first["pagination"] = {"next": f"{NWS}/alerts/active?{query}&cursor=2"}

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/"):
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
        if (
            request.url.path == "/alerts/active"
            and ("zone" if zone else "point") in request.url.params
        ):
            return httpx.Response(
                200, json=second if "cursor" in request.url.params else first
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(send))


@pytest.mark.parametrize("zone", [False, True])
@pytest.mark.parametrize("kind", ["Cancel", "Update"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("hour", [2, 8])
@pytest.mark.parametrize(
    "stamp",
    [
        "stale",
        "future",
        "missing",
        "invalid",
        "fresh",
        "boundary",
        "duplicate",
        "rollback",
        "rollback_old",
    ],
)
def test_page_freshness_controls_replacement(
    zone: bool, kind: str, reverse: bool, hour: int, stamp: str
) -> None:
    scope = "zone_alerts" if zone else "alerts"
    original = ALERT | {
        "geocode": {"UGC": ["PZZ535"]},
        "effective": (NOW + hour * H).isoformat(),
        "expires": (NOW + (hour + 1) * H).isoformat(),
    }
    change = (
        original
        | replacement({"identifier": "initial"}, kind=kind)
        | {
            "event": "Storm Warning",
            "effective": original["effective"],
            "expires": original["expires"],
        }
    )
    first = json.loads(
        page(original, change) if stamp == "duplicate" else page(original)
    )
    second = json.loads(page(change))
    boundary = NOW - timedelta(minutes=CFG.alert_snapshot_minutes)
    if stamp == "missing":
        del second["updated"]
    elif stamp == "invalid":
        second["updated"] = "invalid"
    else:
        second["updated"] = {
            "future": NOW + H,
            "stale": boundary - timedelta(seconds=1),
            "boundary": boundary,
            "duplicate": NOW + H,
            "rollback": NOW + H,
        }.get(stamp, NOW).isoformat()
    if reverse:
        first, second = second, first
    with (
        closing(open_history(Path(":memory:"))) as db,
        _two_pages(first, second, zone) as client,
    ):
        # Initial clock, three successful responses, then evaluation.
        receipts = [NOW, NOW]
        if stamp.startswith("rollback"):
            receipts[0 if reverse else 1] = NOW + H
        ticks = iter(
            [NOW, *([NOW] if zone else []), *receipts, *([] if zone else [NOW]), NOW]
        )
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: next(ticks))
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        valid = stamp in {"fresh", "boundary"}
        assert ("Gale Warning" in records) == (not valid)
        assert ("Storm Warning" in records) == (kind == "Update")
        assert ("alerts" if zone else "zone_alerts") in json.loads(failures)
        if not valid:
            name = scope if reverse else scope + ":1"
            suffix = (
                " incomplete snapshot"
                if stamp in {"missing", "invalid"}
                else " stale snapshot"
            )
            assert name + suffix in json.loads(failures)
            assert scope + " checked, no known active hazard" not in late.diagnostics
            assert "Gale Warning" in late.reasons
        blocked = not valid or kind == "Update"
        assert early.status == (
            Status.BLOCKED if blocked and hour == 2 else Status.UNKNOWN
        )
        assert late.status == (Status.BLOCKED if blocked else Status.UNKNOWN)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


@pytest.mark.parametrize(
    "case", ["discovery", "nested", "undecodable", "shape", "failed"]
)
def test_bad_response_keeps_afternoon_warning(case: str) -> None:
    deep = "[" * 20000 + '"PRIVATE_MARKER"' + "]" * 20000
    warning = ALERT | {
        "effective": (NOW + 8 * H).isoformat(),
        "expires": (NOW + 9 * H).isoformat(),
    }

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/") and case == "discovery":
            return httpx.Response(200, text=deep)
        if "cursor" in request.url.params:
            if case == "failed":
                return httpx.Response(404)
            return httpx.Response(
                200,
                text={"nested": deep, "undecodable": "PRIVATE_MARKER", "shape": "[]"}[
                    case
                ],
            )
        if request.url.path == "/alerts/active":
            payload = json.loads(page(warning))
            if case != "discovery":
                payload["pagination"] = {
                    "next": f"{NWS}/alerts/active?point={POINT.key}&cursor=2"
                }
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: NOW)
        assert (early.status, late.status) == (Status.UNKNOWN, Status.BLOCKED)
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        assert "Gale Warning" in records and "PRIVATE_MARKER" not in failures
        assert "PRIVATE_MARKER" not in str(late.diagnostics)
        assert ("grid" if case == "discovery" else "alerts pagination") in json.loads(
            failures
        )
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


@pytest.mark.parametrize(
    "metadata", [False, 0, 1, [], {}, "", {"next": False}, {"next": 42}, None]
)
def test_terminal_pagination_shape(metadata: object) -> None:
    _, diagnostics = alert_run(json.loads(page()) | {"pagination": metadata})
    assert ("alerts pagination" in diagnostics) == (metadata is not None)
    assert ("alerts checked, no known active hazard" in diagnostics) == (
        metadata is None
    )


def test_broken_continuation_cannot_authorize_cancellation() -> None:
    change = replacement({"identifier": "initial"})
    states, diagnostics = alert_run(
        json.loads(page(ALERT, change)) | {"pagination": False}
    )
    assert states[:2] == [Status.BLOCKED, Status.BLOCKED]
    assert "alerts pagination" in diagnostics


@pytest.mark.parametrize("hour", [2, 8])
@pytest.mark.parametrize(
    "case",
    [
        "type",
        "features",
        "feature",
        "invalid",
        "missing",
        "future",
        "stale",
        "complete",
    ],
)
def test_terminal_page_controls_prior_cancellation(case: str, hour: int) -> None:
    warning = ALERT | {
        "effective": (NOW + hour * H).isoformat(),
        "expires": (NOW + (hour + 1) * H).isoformat(),
    }
    cancel = replacement({"identifier": "initial"})
    first = json.loads(page(warning, cancel))
    first["pagination"] = {"next": f"{NWS}/alerts/active?point={POINT.key}&cursor=2"}
    terminal = json.loads(page())
    if case == "missing":
        del terminal["updated"]
    else:
        terminal.update(
            {
                "type": {"type": "garbage"},
                "features": {"features": False},
                "feature": {"features": [None]},
                "invalid": {"updated": "invalid"},
                "future": {"updated": (NOW + H).isoformat()},
                "stale": {
                    "updated": (
                        NOW - timedelta(minutes=CFG.alert_snapshot_minutes + 1)
                    ).isoformat()
                },
                "complete": {"pagination": None},
            }[case]
        )

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/"):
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
        if "zone" in request.url.params:
            zone = {"geocode": {"UGC": ["PZZ535"]}}
            return httpx.Response(200, text=page(warning | zone, cancel | zone))
        if "point" in request.url.params:
            return httpx.Response(
                200, json=terminal if "cursor" in request.url.params else first
            )
        return httpx.Response(404)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: NOW)
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        broken = case != "complete"
        assert ("Gale Warning" in records) == broken
        assert ("alerts checked, no known active hazard" in late.diagnostics) == (
            not broken
        )
        assert "zone_alerts checked, no known active hazard" in late.diagnostics
        assert any(f.startswith("alerts") for f in json.loads(failures)) == broken
        assert early.status == (
            Status.BLOCKED if broken and hour == 2 else Status.UNKNOWN
        )
        assert late.status == (Status.BLOCKED if broken else Status.UNKNOWN)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


@pytest.mark.parametrize("zone", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "kind,fields,valid",
    [
        *(
            ("Update", {field: value}, False)
            for field in ("onset", "ends")
            for value in (False, 0, "", [], {})
        ),
        *(
            (kind, {"id": key}, False)
            for kind in ("Cancel", "Update")
            for key in ("", " ", " next", "next ")
        ),
        ("Update", {"onset": None, "ends": None}, True),
        ("Update", {}, True),
        ("Cancel", {}, True),
    ],
)
def test_cap_operation_fields(
    zone: bool, reverse: bool, kind: str, fields: dict, valid: bool
) -> None:
    scope = "zone_alerts" if zone else "alerts"
    region = {"geocode": {"UGC": ["PZZ535"]}}
    original = (
        ALERT
        | region
        | {"effective": (NOW + 8 * H).isoformat(), "expires": (NOW + 9 * H).isoformat()}
    )
    change = (
        replacement({"identifier": "initial"}, kind=kind)
        | region
        | {
            "event": "Storm Warning",
            "effective": (NOW + 11 * H).isoformat(),
            "expires": (NOW + 12 * H).isoformat(),
        }
        | fields
    )
    pages = [json.loads(page(original)), json.loads(page(change))]
    if reverse:
        pages.reverse()
    with (
        closing(open_history(Path(":memory:"))) as db,
        _two_pages(*pages, zone) as client,
    ):
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: NOW)
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        assert ("Gale Warning" in records) == (not valid)
        assert ("Storm Warning" in records) == (
            kind == "Update" and (valid or "id" in fields)
        )
        assert (scope + " incomplete lifecycle" in json.loads(failures)) == (not valid)
        if not valid:
            assert scope + " checked, no known active hazard" not in late.diagnostics
        assert early.status == Status.UNKNOWN
        assert late.status == (Status.UNKNOWN if valid else Status.BLOCKED)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


@pytest.mark.parametrize("zone", [False, True])
@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "case", ["references", "identifier", "updated", "pagination", "next", "valid"]
)
def test_raw_duplicate_alert_fields(
    zone: bool, split: bool, reverse: bool, case: str
) -> None:
    scope = "zone_alerts" if zone else "alerts"
    query = "zone=PZZ535" if zone else "point=" + POINT.key
    region = {"geocode": {"UGC": ["PZZ535"]}}
    warning = (
        ALERT
        | region
        | {"effective": (NOW + 8 * H).isoformat(), "expires": (NOW + 9 * H).isoformat()}
    )
    cancel = replacement({"identifier": "initial"}) | region
    terminal = page(cancel) if split else page(warning, cancel)
    url = f"{NWS}/alerts/active?{query}&cursor=3"

    def duplicate(name: str, good: object, bad: object) -> str:
        fields = [json.dumps(name) + ": " + json.dumps(v) for v in (good, bad)]
        return ", ".join(reversed(fields) if reverse else fields)

    if case in ("references", "identifier", "updated"):
        good = {
            "references": cancel["references"],
            "identifier": "initial",
            "updated": NOW.isoformat(),
        }[case]
        terminal = terminal.replace(
            json.dumps(case) + ": " + json.dumps(good),
            duplicate(case, good, "PRIVATE_MARKER"),
        )
    elif case in ("pagination", "next"):
        field = (
            duplicate("pagination", {"next": url}, None)
            if case == "pagination"
            else '"pagination":{' + duplicate("next", url, url + "0") + "}"
        )
        terminal = terminal[:-1] + "," + field + "}"
    first = json.loads(page(warning))
    first["pagination"] = {"next": f"{NWS}/alerts/active?{query}&cursor=2"}
    calls = []

    def send(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/points/"):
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
        if request.url.path == "/alerts/active":
            if ("zone" if zone else "point") not in request.url.params:
                return httpx.Response(200, text=page())
            calls.append(request.url.params.get("cursor"))
            return httpx.Response(
                200, text=json.dumps(first) if split and len(calls) == 1 else terminal
            )
        return httpx.Response(404)

    with (
        closing(open_history(Path(":memory:"))) as db,
        httpx.Client(transport=httpx.MockTransport(send)) as client,
    ):
        early, late, *_ = run_once(db, CFG, POINT, client, lambda: NOW)
        failures, records = db.execute("SELECT failures,records FROM runs").fetchone()
        assert calls == ([None, "2"] if split else [None])
        valid = case == "valid"
        assert ("Gale Warning" in records) == (not valid)
        assert early.status == Status.UNKNOWN and late.status == (
            Status.UNKNOWN if valid else Status.BLOCKED
        )
        assert (scope + " checked, no known active hazard" in late.diagnostics) == valid
        assert "PRIVATE_MARKER" not in failures + str(late.diagnostics)
        assert db.execute("SELECT count(*) FROM outbox").fetchone() == (0,)


def test_duplicate_event_never_creates_positive_warning() -> None:
    raw = page(ALERT).replace(
        '"event": "Gale Warning"', '"event": "Storm Warning", "event": "Gale Warning"'
    )
    rows, incomplete = alert_pages([(raw, NOW, "alerts")], POINT.key, NOW)
    assert incomplete and not rows
