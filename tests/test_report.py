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
