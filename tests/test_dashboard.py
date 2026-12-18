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
