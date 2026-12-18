import json
import sys
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from swellbot.archive import main, readonly
from swellbot.config import Settings
from swellbot.evaluate import evaluate
from swellbot.gaps import gap_report
from swellbot.history import open_history, save
from swellbot.models import MarineForecast, Status

CFG = Settings.load(Path(__file__).parents[1] / "config.example.yaml")
DAY = date(2026, 3, 8)
H = timedelta(hours=1)


def test_pacific_gap_sampling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "history.db"
    # 23:30 Pacific on March 7. Spring-forward makes the lead just 5.5 hours.
    poll = datetime(2026, 3, 8, 7, 30, tzinfo=UTC)
    start = datetime(2026, 3, 8, 13, tzinfo=UTC)
    base = MarineForecast(
        source="NWS grid",
        location="private",
        product="grid",
        issued_at=poll,
        retrieved_at=poll,
        valid_from=start,
        valid_until=start + 6 * H,
        hazards=(),
        **CFG.limits.model_dump(),
    )
    stale = base.model_copy(
        update={
            "native_field": "windSpeed",
            "issued_at": poll - 5 * H,
            "wind_knots": 2,
            "hazards": None,
        }
    )
    warning = MarineForecast(
        source="NWS alerts",
        location="private",
        issued_at=poll,
        retrieved_at=poll,
        valid_from=start + 7 * H,
        valid_until=start + 8 * H,
        hazards=("Gale Warning",),
    )
    with closing(open_history(path)) as db:
        assert "No matching assessments" in gap_report(db, "private", DAY, DAY)
        for i, location in enumerate(
            ("private", "private", "other", "private", "private")
        ):
            at = start + H if i == 4 else poll + timedelta(minutes=i)
            results = evaluate(
                [base, stale, stale, warning], at, CFG, ["unavailable alerts"]
            )
            pair = [r for r in results if r.start == start]
            assert len(pair) == 2 and pair[1].status == Status.BLOCKED
            save(db, location, at, CFG, {}, [], [], results)
            if i == 3:
                for window, raw in db.execute(
                    "SELECT window,details FROM results WHERE run_id=4"
                ).fetchall():
                    old = json.loads(raw)
                    del old["evidence"]
                    db.execute(
                        "UPDATE results SET details=? WHERE run_id=4 AND window=?",
                        (json.dumps(old), window),
                    )
                db.commit()
    before = path.read_bytes()
    with closing(readonly(path)) as db:
        report = gap_report(db, "private", DAY, DAY)
        assert db.total_changes == 0
        assert "No matching" in gap_report(
            db, "private", DAY - timedelta(days=10), DAY - timedelta(days=9)
        )
        with pytest.raises(ValueError):
            gap_report(db, "private", DAY, DAY - timedelta(days=1))
    lines = report.splitlines()[1:]
    assert len(lines) == 6
    early = next(
        line for line in lines if line.startswith("lead=1 06–12 prospective |")
    )
    late = next(line for line in lines if line.startswith("lead=1 06–15 prospective |"))
    assert "polls=2 dates=1 BLOCKED=0 unresolved hazards=2" in early
    assert "polls=2 dates=1 BLOCKED=2 unresolved hazards=2" in late
    for line in (early, late):
        assert (
            "conflicting wind_knots=2" in line and "stale/future wind_knots=2" in line
        )
    assert "missing" not in early
    for name in (*CFG.limits.model_dump(), "hazards"):
        assert f"missing {name}=2" in late
    assert "lead=0 06–15 elapsed | polls=1 dates=1 BLOCKED=1" in report
    assert "lead=1 06–15 prospective unassessable | polls=1 dates=1 BLOCKED=1" in report
    assert "private" not in report and "never establishes clearance" in report
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "archive",
            "gaps",
            "--database",
            str(path),
            "--location",
            "private",
            "--first",
            str(DAY),
            "--last",
            str(DAY),
        ],
    )
    main()
    assert capsys.readouterr().out == report + "\n"
    assert path.read_bytes() == before


def test_multiple_dates_and_explicit_empty_intervals(tmp_path: Path) -> None:
    path = tmp_path / "multi.db"
    with closing(open_history(path)) as db:
        for day in (7, 8, 9):
            at = datetime(2026, 3, day, 12, tzinfo=UTC)
            row = evaluate([], at, CFG)[0].model_copy(
                update={
                    "evidence": (),
                    "reasons": ("future hazard coverage unverified",),
                }
            )
            save(db, "private", at, CFG, {}, [], [], [row])
        db.execute(
            "UPDATE results SET details=? WHERE run_id=3",
            (json.dumps({"evidence": None}),),
        )
        db.commit()
    with closing(readonly(path)) as db:
        lines = gap_report(
            db, "private", date(2026, 3, 7), date(2026, 3, 9)
        ).splitlines()
        assert lines[1:] == [
            "lead=0 06–12 prospective | polls=2 dates=2 BLOCKED=0 unresolved hazards=2",
            "lead=0 06–12 prospective unassessable | polls=1 dates=1 BLOCKED=0",
        ]
