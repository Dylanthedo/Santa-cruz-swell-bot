"""Foreground, read-only monitoring. Never infer future clearance from active alerts."""

import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from .config import Settings
from .evaluate import Result, evaluate
from .geography import assess_area
from .hazards import alert_pages, covers, empty_grid_intervals, grid_alerts
from .history import open_history, save
from .mop import COVERAGE_LABEL, sample_coverage, samples
from .normalize import buoy, grid, instant, tides
from .providers import BUOYS, Point, collect


def utc_now() -> datetime:
    return datetime.now(UTC)


def run_once(
    db: sqlite3.Connection,
    cfg: Settings,
    point: Point,
    client: httpx.Client,
    clock: Callable[[], datetime] = utc_now,
) -> list[Result]:
    received: dict[str, datetime] = {}
    products, failed = collect(
        client,
        point,
        clock().astimezone(cfg.timezone).date(),
        cfg.forecast_days,
        retrieved=received,
        clock=clock,
    )
    now = clock()
    rows = []
    context = {"retrieved": json.dumps({k: v.isoformat() for k, v in received.items()})}
    errors = (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
        AttributeError,
        RecursionError,
        OSError,
    )
    diagnostics = []
    for scope in ("alerts", "zone_alerts"):
        pages = []
        for name, raw in products.items():
            if name.split(":")[0] != scope:
                continue
            try:
                page = json.loads(raw)
                if page["type"] != "FeatureCollection" or not isinstance(
                    page["features"], list
                ):
                    raise ValueError
                pages.append((raw, received[name], name))
                updated = instant(page["updated"])
                if updated > received[name] or now - updated > timedelta(
                    minutes=cfg.alert_snapshot_minutes
                ):
                    failed.append(name + " stale snapshot")
            except errors:
                failed.append(name + " incomplete snapshot")
        warnings, incomplete = alert_pages(pages, point.key, now)
        rows.extend(warnings)
        if incomplete:
            failed.append(scope + " incomplete lifecycle")
        if pages and not warnings and not any(f.startswith(scope) for f in failed):
            diagnostics.append(scope + " checked, no known active hazard")
        elif not pages:
            diagnostics.append(scope + " unavailable")

    zone = None
    cell = None
    try:
        if any(f.startswith("point geometry") for f in failed):
            raise ValueError
        zone_url = json.loads(products["point"])["properties"]["forecastZone"]
        if zone_url.startswith("https://api.weather.gov/zones/forecast/"):
            zone = zone_url.removeprefix("https://api.weather.gov/zones/forecast/")
    except errors:
        pass
    checked = []
    grid_events = []
    if "grid" in products:
        raw = products["grid"]
        stamp = received["grid"]
        try:
            props = json.loads(raw)["properties"]
            expected = json.loads(products["point"])["properties"]["forecastGridData"]
            if all(k in props for k in ("gridId", "gridX", "gridY")):
                if not expected.endswith(
                    f"/{props['gridId']}/{props['gridX']},{props['gridY']}"
                ):
                    raise ValueError
                cell = expected.removeprefix("https://api.weather.gov/gridpoints/")
            else:
                failed.append("grid identity unverified")
        except errors:
            failed.append("grid mismatch")
        else:
            try:
                warnings, incomplete = grid_alerts(raw, stamp)
                grid_events = warnings
                rows.extend(
                    w.model_copy(
                        update={"location": point.key, "product": "grid hazards"}
                    )
                    for w in warnings
                )
                if incomplete:
                    failed.append("grid hazards")
                issued = instant(props["updateTime"])
                if issued > stamp:
                    failed.append("grid future issue time")
                elif now - issued > timedelta(
                    minutes=cfg.grid_max_age_minutes or cfg.max_age_minutes
                ):
                    failed.append("grid stale")
                elif not incomplete and "grid identity unverified" not in failed:
                    checked = empty_grid_intervals(raw)
            except errors:
                failed.append("grid hazards")
            try:
                rows.extend(grid(raw, stamp, location=point.key, findings=failed))
            except errors:
                failed.append("grid")
    for name, raw in products.items():
        stamp = received[name]
        try:
            if name in BUOYS:
                obs = buoy(raw, BUOYS[name], stamp)
                if obs.observed_at > stamp or now - obs.observed_at > timedelta(
                    minutes=cfg.observation_max_age_minutes
                ):
                    failed.append(name + " observation stale or future")
                context[name] = obs.model_dump_json()
            elif name == "tides":
                context[name] = json.dumps(
                    [t.model_dump(mode="json") for t in tides(raw, stamp)]
                )
        except errors:
            failed.append(name)
    spans = []
    sample_state = "missing"
    missing = [key for key in ("mop_metadata", "mop") if key not in products]
    if missing:
        failed.extend(
            "SC150 missing "
            + ("metadata" if key == "mop_metadata" else "forecast data")
            for key in missing
        )
    else:
        try:
            modeled = samples(
                products["mop_metadata"],
                products["mop"],
                received["mop"],
                metadata_retrieved=received["mop_metadata"],
            )
        except errors:
            sample_state = "rejected"
            failed.append("SC150 inconsistent or invalid evidence, pairing rejected")
        else:
            sample_state = "available"
            spans = [(r.valid_from, r.valid_until) for r in modeled]
            diagnostics.append("SC150 model run pairing unverified, context only")
            if now - modeled[0].metadata_created_at > timedelta(
                minutes=cfg.mop_max_age_minutes
            ):
                sample_state = "stale metadata"
                failed.append("SC150 stale metadata")
            context["mop"] = json.dumps([r.model_dump(mode="json") for r in modeled])
    diagnostics.extend(
        assess_area(
            cfg.candidate_area, point, now.astimezone(cfg.timezone).date(), zone, cell
        )
    )
    problems = [
        f"unavailable {name}"
        for name in failed
        if name.startswith(("alerts", "zone_alerts", "grid", "unverified"))
    ]
    problems.extend(
        ["rental area pending verification", "future hazard coverage unverified"]
    )
    results = evaluate(rows, now, cfg, problems, location=point.key)
    for result in results:
        if result.start >= result.end:
            detail = f"{COVERAGE_LABEL} {result.window} | invalid elapsed window"
        else:
            covered, uncovered, largest = sample_coverage(
                result.start, result.end, spans
            )
            detail = (
                f"{COVERAGE_LABEL} {result.window} | {sample_state} | "
                f"covered {covered} | uncovered {uncovered} | largest gap {largest}"
            )
        result.diagnostics = (*diagnostics, *failed, detail)
        if any(
            event.valid_from < result.end and event.valid_until > result.start
            for event in grid_events
        ):
            result.grid_hazard_check = "grid hazard listed"
        elif covers(checked, result.start, result.end):
            result.grid_hazard_check = "grid hazard layer checked, no listed event"
        else:
            result.grid_hazard_check = "grid hazard coverage incomplete"
    products.update({"normalized_" + key: value for key, value in context.items()})
    # Retain only the source rows used. Buoy feeds include weeks of older records.
    for name in BUOYS.keys() & products.keys():
        products[name] = "\n".join(products[name].splitlines()[:3])
    save(db, point.key, now, cfg, products, rows, failed, results)
    return results


def monitor(path: Path, cfg: Settings, point: Point, repeat: bool) -> None:
    lock_path = Path(str(path.resolve()) + ".lock.db")
    with closing(sqlite3.connect(lock_path, timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        with (
            closing(open_history(path)) as db,
            httpx.Client(
                headers={"User-Agent": "SantaCruzSwellBot/0.1 (marine monitoring)"}
            ) as client,
        ):
            while True:
                started = time.monotonic()
                results = run_once(db, cfg, point, client)
                if results:
                    print(
                        "Product diagnostics",
                        ", ".join(
                            d
                            for d in results[0].diagnostics
                            if not d.startswith(COVERAGE_LABEL)
                        ),
                        flush=True,
                    )
                for result in results:
                    print(
                        result.window,
                        result.status,
                        result.grid_hazard_check,
                        *(
                            d
                            for d in result.diagnostics
                            if d.startswith(COVERAGE_LABEL)
                        ),
                        ", ".join(result.reasons),
                        flush=True,
                    )
                if not repeat:
                    return
                elapsed = time.monotonic() - started
                period = cfg.poll_minutes * 60
                time.sleep(period - elapsed % period)
