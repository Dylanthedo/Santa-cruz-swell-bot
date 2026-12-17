"""Foreground, read-only monitoring. Never infer future clearance from active alerts."""

import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .config import Settings
from .evaluate import Result, evaluate
from .hazards import alerts, grid_alerts
from .history import open_history, save
from .normalize import buoy, grid, tides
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
    products, failed = collect(
        client, point, clock().astimezone(cfg.timezone).date(), cfg.forecast_days
    )
    now = clock()
    rows = []
    context = {}
    # Decode grid warnings independently so bad measurement units cannot mask them.
    if "grid" in products:
        try:
            warnings, incomplete = grid_alerts(products["grid"], now)
            rows.extend(warnings)
            if incomplete:
                failed.append("grid hazards")
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OverflowError,
            AttributeError,
            RecursionError,
        ):
            failed.append("grid hazards")
    for name, raw in products.items():
        try:
            if name == "grid":
                rows.extend(grid(raw, now))
            elif name == "alerts":
                warnings, incomplete = alerts(raw, now)
                rows.extend(warnings)
                if incomplete:
                    failed.append(name)
            elif name in BUOYS:
                context[name] = buoy(raw, BUOYS[name], now).model_dump_json()
            elif name == "tides":
                context[name] = json.dumps(
                    [t.model_dump(mode="json") for t in tides(raw, now)]
                )
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OverflowError,
            AttributeError,
            RecursionError,
        ):
            failed.append(name)
    problems = [
        f"unavailable {name}"
        for name in failed
        if name in {"alerts", "grid", "grid hazards"}
    ]
    problems.append("future hazard coverage unverified")
    results = evaluate(rows, now, cfg, problems)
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
                for result in results:
                    print(
                        result.window,
                        result.status,
                        ", ".join(result.reasons),
                        flush=True,
                    )
                if not repeat:
                    return
                elapsed = time.monotonic() - started
                period = cfg.poll_minutes * 60
                time.sleep(period - elapsed % period)
