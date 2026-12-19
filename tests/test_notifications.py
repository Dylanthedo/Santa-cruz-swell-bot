import json
import socket
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.archive import readonly
from swellbot.assessment import strict_json
from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.history import open_history, save
from swellbot.models import Status
from swellbot.notifications import preview, simulate

CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)
MIN = timedelta(minutes=1)


@pytest.mark.parametrize(
    "case",
    [
        "body",
        "window",
        "location",
        "prior location",
        "prior status",
        "prior corrupt",
        "prior bounds",
        "status",
        "malformed",
        "missing",
        "repeat",
        "legacy",
        "bounds",
        "valid",
    ],
)
def test_verify_simulation(
    tmp_path: Path,
    case: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(socket, "socket", None)
    path = tmp_path / "check.db"
    first, second, *_ = evaluate([], NOW, CFG)
    entry = first.model_copy(update={"status": Status.FAVORABLE})
    other = second.model_copy(update={"status": Status.FAVORABLE})
    loss = first.model_copy(update={"status": Status.BLOCKED})
    with closing(open_history(path)) as db:
        save(db, "A", NOW, CFG, {}, [], [], [entry])
        save(db, "B", NOW + MIN, CFG, {}, [], [], [entry])
        save(db, "A", NOW + 2 * MIN, CFG, {}, [], [], [loss, other])
        key = (first.window,)
        if case == "prior bounds":
            altered = entry.model_copy(update={"end": other.end})
            db.execute(
                "UPDATE results SET end=?,details=? WHERE run_id=1",
                (other.end.isoformat(), altered.model_dump_json()),
            )
        if case == "body":
            db.execute(
                "UPDATE outbox SET body=? WHERE run_id=3 AND window=?",
                (preview(None, entry) + " PRIVATE_MARKER", first.window),
            )
        if case == "window":
            db.execute(
                "UPDATE results SET details=? WHERE run_id=3 AND window=?",
                (other.model_dump_json(), first.window),
            )
        if case in ("location", "prior location"):
            db.execute(
                "UPDATE results SET location='PRIVATE_MARKER' WHERE run_id=? AND window=?",
                (1 if case == "prior location" else 3, first.window),
            )
        if case in ("status", "prior status"):
            db.execute(
                "UPDATE results SET status='UNKNOWN' WHERE run_id=? AND window=?",
                (1 if case == "prior status" else 3, first.window),
            )
        if case in ("malformed", "prior corrupt"):
            db.execute(
                "UPDATE results SET details='PRIVATE_MARKER' WHERE run_id=? AND window=?",
                (1 if case == "prior corrupt" else 3, first.window),
            )
        if case == "missing":
            db.commit()
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("DELETE FROM results WHERE run_id=3 AND window=?", key)
        if case == "repeat":
            db.execute(
                "UPDATE results SET status='BLOCKED',details=? WHERE run_id=1",
                (loss.model_dump_json(),),
            )
        if case == "legacy":
            db.execute(
                "UPDATE outbox SET body='PRIVATE_MARKER' WHERE run_id=3 AND window=?",
                key,
            )
        if case == "bounds":
            db.execute("UPDATE results SET end=start WHERE run_id=3 AND window=?", key)
        db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        messages = simulate(db, NOW + 3 * MIN)
        assert messages == simulate(db, NOW + 3 * MIN)
        assert not simulate(db, NOW + 40 * MIN)
        assert db.total_changes == 0
    assert path.read_bytes() == before
    assert len(messages) == 3
    assert sum("Personal preferences met" in m for m in messages) == 2
    assert any("Marine hazard detected" in m for m in messages) == (case == "valid")
    assert any("suppressed" in m for m in messages) == (case != "valid")
    assert all("SIMULATION ONLY" in m for m in messages)
    print(*messages)
    output = capsys.readouterr()
    assert "PRIVATE_MARKER" not in output.out + output.err


def test_simulation_uses_prior_matching_location_and_window(tmp_path: Path) -> None:
    path = tmp_path / "order.db"
    first, second, *_ = evaluate([], NOW, CFG)
    entry = first.model_copy(update={"status": Status.FAVORABLE})
    with closing(open_history(path)) as db:
        save(db, "A", NOW, CFG, {}, [], [], [first])
        save(db, "B", NOW + MIN, CFG, {}, [], [], [entry])
        save(db, "A", NOW + 2 * MIN, CFG, {}, [], [], [second])
        save(db, "A", NOW + 3 * MIN, CFG, {}, [], [], [entry])
    with closing(readonly(path)) as db:
        messages = simulate(db, NOW + 4 * MIN)
        assert len(messages) == 2 and all(
            "Personal preferences met" in m for m in messages
        )
        assert not simulate(db, entry.start)


@pytest.mark.parametrize("first,last", [(30, 120), (120, 30)])
def test_ambiguous_poll_interval_is_suppressed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: int, last: int
) -> None:
    monkeypatch.setattr(socket, "socket", None)
    path = tmp_path / "interval.db"
    entry = evaluate([], NOW, CFG)[0].model_copy(update={"status": Status.FAVORABLE})
    check = NOW + 31 * MIN
    with closing(open_history(path)) as db:
        save(db, "A", NOW, CFG, {}, [], [], [entry])
        save(db, "B", NOW + 30 * MIN, CFG, {}, [], [], [entry])
        valid = simulate(db, check)
        assert len(valid) == 1 and "run 2" in valid[0] and "FAVORABLE" in valid[0]
        settings = CFG.model_dump(exclude={"poll_minutes"}, mode="json")
        raw = (
            json.dumps(settings)[:-1]
            + f',"poll_minutes":{first},"poll_minutes":{last}}}'
        )
        db.execute("UPDATE runs SET settings=? WHERE id=1", (raw,))
        db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        expected = (*valid, "[SIMULATION ONLY] Unverified previews suppressed: 1")
        assert simulate(db, check) == expected
        assert simulate(db, check) == expected
        assert db.total_changes == 0
    assert path.read_bytes() == before


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_strict_archive_numbers(literal: str) -> None:
    with pytest.raises(ValueError):
        strict_json('{"nested":[' + literal + "]}")
    assert strict_json(json.dumps(literal)) == literal
