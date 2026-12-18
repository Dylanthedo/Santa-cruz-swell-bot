from pathlib import Path

import pytest

from swellbot.dashboard import render, write_snapshot
from swellbot.report import NOTICE, Snapshot


def test_offline_cards(tmp_path: Path) -> None:
    attack = '<script src="https://example.invalid"></script>'
    snapshot = Snapshot(
        attack, (("Morning", "BLOCKED", ("Visibility unavailable", attack)),), (attack,)
    )
    html = render(snapshot)
    assert "<script" not in html and html.count("&lt;script") == 3
    assert "BLOCKED" in html and "Visibility unavailable" in html and NOTICE in html
    assert (
        "default-src 'none'" in html
        and "width=device-width" in html
        and "@media(max-width:" in html
    )
    path = tmp_path / "index.html"
    write_snapshot(snapshot, path)
    with pytest.raises(FileExistsError):
        write_snapshot(snapshot, path)
    assert path.read_text(encoding="utf-8") == html


def test_private_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import closing

    from swellbot.archive import main
    from swellbot.history import open_history

    db = tmp_path / "demo.db"
    with closing(open_history(db)):
        pass
    for name in ("index.html", "bad.local.html.txt", "bad.LOCAL.HTML", "ok.local.html"):
        path = tmp_path / name
        monkeypatch.setattr(
            "sys.argv",
            ["archive", "dashboard", "--database", str(db), "--output", str(path)],
        )
        if name == "ok.local.html":
            main()
            path.write_text("keep", encoding="utf-8")
        with pytest.raises(SystemExit) as err:
            main()
        assert err.value.code == 2
        if name == "ok.local.html":
            assert path.read_text(encoding="utf-8") == "keep"
        else:
            assert not path.exists()
