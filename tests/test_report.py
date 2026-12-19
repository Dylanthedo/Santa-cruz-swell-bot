import json
import socket
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.archive import main
from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.history import open_history, save
from swellbot.models import Status
from swellbot.preflight import main as preflight
from swellbot.report import NOTICE

CONFIG = Path(__file__).parents[1] / "config.example.yaml"
CFG = Settings.load(CONFIG)
NOW = datetime(2026, 1, 1, 13, tzinfo=UTC)


@pytest.mark.parametrize(
    "case",
    [
        "status",
        "crossed",
        "measurement",
        "window",
        "bounds",
        "duplicate",
        "settings",
        "naive",
        "wrong day",
        "legacy",
        "reversed",
        "zero",
        "before",
        "after",
        "boundary",
        "no intervals",
        "empty",
    ],
)
def test_display_integrity(
    case: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(socket, "socket", None)
    path = tmp_path / "archive.db"
    first, second, *_ = evaluate([], NOW, CFG)
    with closing(open_history(path)) as db:
        if case != "empty":
            save(
                db,
                "older",
                NOW - timedelta(minutes=1),
                CFG,
                {},
                [],
                [],
                [first.model_copy(update={"status": Status.FAVORABLE})],
            )
            sibling = second.model_copy(
                update={"status": Status.BLOCKED, "reasons": ("Gale Warning",)}
            )
            save(
                db,
                "test",
                NOW,
                CFG,
                {},
                [],
                [],
                [first.model_copy(update={"status": Status.BLOCKED}), sibling],
            )
            raw = db.execute(
                "SELECT details FROM results WHERE run_id=2 AND window=?",
                (first.window,),
            ).fetchone()[0]
            details = json.loads(raw)
            if case == "legacy":
                del details["evidence"]
            elif case == "no intervals":
                details["evidence"] = []
            elif case in {"reversed", "zero", "before", "after", "boundary"}:
                delta = timedelta(seconds=1)
                start, end = {
                    "reversed": (first.end + delta, first.start),
                    "zero": (first.start, first.start),
                    "before": (first.start - delta, first.end),
                    "after": (first.start, first.end + delta),
                    "boundary": (first.start, first.end),
                }[case]
                details["evidence"] = [
                    {
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                        "finding": "boundary finding"
                        if case == "boundary"
                        else "PRIVATE_MARKER",
                    }
                ]
            else:
                details["reasons"] = ["PRIVATE_MARKER"]
            if case == "status":
                details["status"] = "FAVORABLE"
            if case == "window":
                details["window"] = second.window
            if case == "measurement":
                details["worst"] = {
                    "wind_knots": {
                        "source": "PRIVATE_MARKER",
                        "location": "other",
                        "wind_knots": 1,
                        "issued_at": NOW.isoformat(),
                        "retrieved_at": NOW.isoformat(),
                        "valid_from": details["start"],
                        "valid_until": details["end"],
                    }
                }
            if case == "crossed":
                db.execute(
                    "UPDATE results SET location='other' WHERE run_id=2 AND window=?",
                    (first.window,),
                )
            if case == "bounds":
                db.execute(
                    "UPDATE results SET end=start WHERE run_id=2 AND window=?",
                    (first.window,),
                )
            if case == "wrong day":
                details["window"] = details["window"].replace(
                    "2026-01-01", "2026-01-02"
                )
                db.execute(
                    "UPDATE results SET window=? WHERE run_id=2 AND window=?",
                    (details["window"], first.window),
                )
            if case == "settings":
                db.execute(
                    "UPDATE runs SET settings=? WHERE id=2",
                    ('{"poll_minutes":120,' + CFG.model_dump_json()[1:],),
                )
            if case == "naive":
                db.execute("UPDATE runs SET at='2026-01-01T13:00:00' WHERE id=2")
            raw = json.dumps(details)
            if case == "duplicate":
                raw = '{"status":"FAVORABLE",' + raw[1:]
            db.execute(
                "UPDATE results SET details=? WHERE run_id=2 AND window!=?",
                (raw, second.window),
            )
            db.commit()
    valid = case in {"legacy", "boundary", "no intervals"}
    before = path.read_bytes()
    for command in ("report", "dashboard"):
        repeated = []
        for index in range(2):
            output = tmp_path / f"snapshot{index}.local.html"
            monkeypatch.setattr(
                sys,
                "argv",
                ["archive", command, "--database", str(path), "--output", str(output)],
            )
            if case in {"settings", "naive"}:
                with pytest.raises(SystemExit) as error:
                    main()
                assert error.value.code == 2 and not output.exists()
            else:
                main()
            streams = capsys.readouterr()
            text = (
                streams.out
                + streams.err
                + (output.read_text(encoding="utf-8") if output.exists() else "")
            )
            assert (
                "PRIVATE_MARKER" not in text
                and "FAVORABLE" not in text.split("</head>")[-1]
            )
            if case in {"settings", "naive"}:
                assert "Unable to read" in text
            else:
                assert NOTICE in text
                if case == "empty":
                    assert "No archived runs" in text
                else:
                    assert ("boundary finding" in text) == (case == "boundary")
                    assert "Gale Warning" in text and "BLOCKED" in text
                    assert ("Unverified windows withheld: 1" in text) == (not valid)
            repeated.append(text)
        assert repeated[0] == repeated[1]
    assert preflight(["--config", str(CONFIG), "--database", str(path)]) == (
        1 if valid else 2
    )
    assert path.read_bytes() == before


@pytest.mark.parametrize("legacy", [False, True])
def test_archived_measurement_annotations(
    tmp_path: Path, legacy: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timezone
    from html import unescape

    from swellbot.archive import readonly
    from swellbot.dashboard import render
    from swellbot.models import MarineForecast
    from swellbot.report import latest

    monkeypatch.setattr(socket, "socket", None)
    path = tmp_path / "age.db"
    hour = timedelta(hours=1)
    offset = timezone(-8 * hour)
    noon = NOW + 7 * hour

    def measurement(name: str, age: int, **values: float) -> MarineForecast:
        return MarineForecast(
            source="NWS grid",
            native_field=name,
            product="grid",
            issued_at=(NOW - age * hour).astimezone(offset),
            retrieved_at=(NOW - timedelta(minutes=15)).astimezone(offset),
            valid_from=NOW + hour,
            valid_until=noon + 3 * hour,
            **values,
        )

    wind = measurement("windSpeed", 6, wind_knots=9)
    gust = measurement("windGust", 1, gust_knots=5)
    wave = measurement("waveHeight", 1, wave_ft=1)
    conflict = wave.model_copy(update={"wave_ft": 0.5, "valid_from": noon})
    warning = MarineForecast(
        source="NWS alerts",
        issued_at=NOW,
        retrieved_at=NOW,
        valid_from=noon,
        valid_until=noon + hour,
        hazards=("Gale Warning",),
    )
    results = evaluate([wind, gust, wave, conflict, warning], NOW, CFG)[:2]
    with closing(open_history(path)) as db:
        save(db, "test", NOW, CFG, {"grid": "PRIVATE_MARKER"}, [], [], results)
        if legacy:
            for key, raw in db.execute("SELECT window,details FROM results").fetchall():
                details = json.loads(raw)
                del details["evidence"]
                db.execute(
                    "UPDATE results SET details=? WHERE window=?",
                    (json.dumps(details), key),
                )
            db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        snapshot = latest(db)
        assert latest(db) == snapshot and db.total_changes == 0
    assert path.read_bytes() == before
    text = snapshot.text()
    html = unescape(render(snapshot))
    assert "PRIVATE_MARKER" not in text + html
    assert [s for _, s, _ in snapshot.windows] == ["UNKNOWN", "BLOCKED"]
    assert "Gale Warning" in text and "outside preference wind_knots" in html
    for index, (_, _, lines) in enumerate(snapshot.windows):
        wind_line = next(item for item in lines if item.startswith("Wind 9.00"))
        wave_line = next(
            item for item in lines if item.startswith("Significant wave height 1.00")
        )
        gust_line = next(item for item in lines if item.startswith("Gusts 5.00"))
        for measurement_line in (wind_line, wave_line, gust_line):
            assert measurement_line in html and measurement_line in text
            assert ("Legacy record, freshness unknown" in measurement_line) == legacy
        assert "issued 2025-12-31 23:00 PST" in wind_line
        assert "retrieved 2026-01-01 04:45 PST" in wind_line
        assert "issue age at poll 6:00:00" in wind_line
        assert "receipt age at poll 0:15:00" in wind_line
        assert ("stale or future" in wind_line) == (not legacy)
        assert "Recorded field uncertainty" not in gust_line
        assert ("conflicting" in wave_line) == (index == 1 and not legacy)


def test_field_annotations_respect_disjoint_intervals(tmp_path: Path) -> None:
    from swellbot.archive import readonly
    from swellbot.models import MarineForecast
    from swellbot.report import latest

    noon = NOW + timedelta(hours=7)
    early = MarineForecast(
        source="NWS grid",
        issued_at=NOW,
        retrieved_at=NOW,
        valid_from=NOW,
        valid_until=noon,
        wind_knots=9,
        native_field="windSpeed",
    )
    later = early.model_copy(
        update={
            "valid_from": noon,
            "valid_until": noon + timedelta(hours=2),
            "wind_knots": 3,
        }
    )
    other = later.model_copy(
        update={
            "wind_knots": 4,
            "issued_at": NOW - timedelta(hours=7),
            "native_field": None,
        }
    )
    result = evaluate([early, later, other], NOW, CFG)[1]
    path = tmp_path / "nonoverlap.db"
    with closing(open_history(path)) as db:
        save(db, "test", NOW, CFG, {}, [], [], [result])
    with closing(readonly(path)) as db:
        text = latest(db).text()
    assert "conflicting wind_knots" in text and "stale or future evidence" in text
    assert "Recorded field uncertainty" not in text
