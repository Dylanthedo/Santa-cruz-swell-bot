"""One self-contained HTML snapshot. No scripts, server or telemetry."""

from html import escape
from pathlib import Path

from .report import NOTICE, Snapshot

HEADER = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SwellBot · Local archive</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#eff4f5;color:#153345;font:1rem/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{width:min(70rem,94%);margin:2rem auto}
header{background:#113449;color:white;padding:1.5rem;border-radius:1rem}
h1{margin:.3rem 0;font-size:clamp(1.6rem,5vw,2.6rem);letter-spacing:-.035em}
small{letter-spacing:.13em;color:#9be8da;font-weight:700}
aside{padding:.85rem 1rem;background:#fff3d5;color:#644200;margin:1rem 0;border-left:.3rem solid #c77814}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}
article,details{min-width:0;background:white;border:1px solid #ccdade;border-radius:.9rem;padding:1rem}
strong{background:#e2e9f3;color:#304564;border-radius:.4rem;padding:.25rem .55rem;font-size:.87rem}
.BLOCKED{background:#ffe2db;color:#922906}
.NOT_IDEAL{background:#fff2cc;color:#714800}
.FAVORABLE{background:#daf4ed;color:#095951}
h2{font-size:1rem;line-height:1.6;margin:.9rem 0}
summary{cursor:pointer;color:#07596c;font-weight:650;padding:.6rem 0}
details{padding:0;border:none;border-radius:0}
main>details{margin-top:1rem;padding:.5rem 1rem;border-radius:.8rem}
ul{padding-left:1.15rem}li{margin:.45rem 0}
@media(max-width:46rem){section{grid-template-columns:minmax(0,1fr)}main{margin:1rem auto}header{padding:1rem}}
</style></head><body><main><header><small>SANTA CRUZ · LOCAL ARCHIVE</small>
<h1>SwellBot fishing windows</h1>"""


def details(title: str, lines: tuple[str, ...]) -> str:
    items = "".join(f"<li>{escape(line)}</li>" for line in lines)
    return f"<details><summary>{escape(title)}</summary><ul>{items}</ul></details>"


def render(snapshot: Snapshot) -> str:
    parts = [
        HEADER,
        escape(snapshot.heading),
        "</header>",
        f"<aside>{NOTICE}</aside><section>",
    ]
    for title, status, lines in snapshot.windows:
        label = escape(status)
        parts.append(
            f'<article><strong class="{label}">{label}</strong><h2>{escape(title)}</h2>'
        )
        parts.append(details("Reasons and measurements", lines))
        parts.append("</article>")
    parts.append("</section>")
    if snapshot.diagnostics:
        parts.append(details("Source checks", snapshot.diagnostics))
    return "".join(parts) + "</main></body></html>"


def write_snapshot(snapshot: Snapshot, path: Path) -> None:
    with path.open("x", encoding="utf-8") as file:
        file.write(render(snapshot))
