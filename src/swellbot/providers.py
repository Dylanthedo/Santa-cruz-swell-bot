"""Read-only public products. No default fishing coordinates."""

import json
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from time import sleep
from urllib.parse import parse_qs, urlsplit

import httpx

from .geography import Point as Point
from .geography import discovery_error
from .hazards import decode_alert_page
from .mop import COLUMNS, MOP

NWS = "https://api.weather.gov"
BUOYS = {"ndbc": "46042", "cdip": "46236", "point_buoy": "46269"}


def discovery_properties(
    raw: str, point: Point, failed: list[str] | None = None
) -> dict:
    """Never select a route from a duplicated discovery member."""
    duplicate = object()
    ambiguous = False

    def members(pairs: list[tuple[str, object]]) -> dict[str, object]:
        nonlocal ambiguous
        fields = {}
        for key, value in pairs:
            if key in fields:
                ambiguous = True
                value = duplicate
            fields[key] = value
        return fields

    data = json.loads(raw, object_pairs_hook=members)
    if ambiguous and failed is not None:
        failed.append("point duplicate fields")
    if not isinstance(data, dict) or data.get("type") is duplicate:
        raise ValueError("Invalid point response")
    error = discovery_error(data, point)
    if error:
        if failed is not None:
            failed.append(error)
        raise ValueError("Invalid geometry")
    props = data.get("properties")
    if not isinstance(props, dict):
        raise ValueError("Invalid properties")
    return {key: value for key, value in props.items() if value is not duplicate}


def read(client: httpx.Client, url: str, **params: str) -> str:
    for attempt in range(2):
        try:
            response = client.get(
                url, params=params or None, timeout=12, follow_redirects=False
            )
            if response.status_code not in {502, 503, 504} or attempt:
                response.raise_for_status()
                return response.text
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt:
                raise
        sleep(1)
    raise RuntimeError("unreachable")


def collect(
    client: httpx.Client,
    point: Point,
    start: date,
    days: int,
    *,
    retrieved: dict[str, datetime] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> tuple[dict[str, str], list[str]]:
    products: dict[str, str] = {}
    failed: list[str] = []

    def fetch(key: str, url: str, **params: str) -> bool:
        try:
            products[key] = read(client, url, **params)
            if retrieved is not None:
                retrieved[key] = clock() if clock else datetime.now(UTC)
            return True
        except (httpx.HTTPError, httpx.InvalidURL):
            failed.append(key)
            return False

    def pages(name: str, filter_key: str, value: str) -> None:
        url = NWS + "/alerts/active"
        params = {filter_key: value}
        seen = set()
        for index in range(5):
            key = name if not index else f"{name}:{index}"
            if not fetch(key, url, **params):
                if index:
                    break
                return
            try:
                page, _ = decode_alert_page(products[key])
                if page.get("pagination") is None:
                    return
                url = page["pagination"]["next"]
                if not isinstance(url, str):
                    break
                parsed = urlsplit(url)
                query = parse_qs(
                    parsed.query, keep_blank_values=True, strict_parsing=True
                )
                cursors = query.pop("cursor", [])
                if not (
                    parsed.scheme == "https"
                    and parsed.netloc == "api.weather.gov"
                    and parsed.path == "/alerts/active"
                    and not parsed.fragment
                    and query == {filter_key: [value]}
                    and len(cursors) == 1
                    and cursors[0].strip()
                    and url not in seen
                ):
                    break
                seen.add(url)
                params = {}
            except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
                break
        failed.append(name + " pagination")

    pages("alerts", "point", point.key)
    if fetch("point", NWS + "/points/" + point.key):
        try:
            props = discovery_properties(products["point"], point, failed)
            zone = props.get("forecastZone")
            if zone == NWS + "/zones/forecast/PZZ535":
                pages("zone_alerts", "zone", "PZZ535")
            else:
                failed.append("unverified marine zone")
            grid = props["forecastGridData"]
            if not re.fullmatch(
                r"https://api\.weather\.gov/gridpoints/[A-Z]+/\d+,\d+", grid
            ):
                raise ValueError
            fetch("grid", grid)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            failed.append("grid")
    else:
        failed.append("grid")
    for name, station in BUOYS.items():
        fetch(name, f"https://www.ndbc.noaa.gov/data/realtime2/{station}.txt")
    fetch("mop_metadata", MOP + ".das")
    fetch("mop", MOP + ".ascii?" + COLUMNS)
    fetch(
        "tides",
        "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter",
        product="predictions",
        station="9413745",
        datum="MLLW",
        interval="hilo",
        time_zone="gmt",
        units="english",
        format="json",
        application="SantaCruzSwellBot",
        begin_date=start.strftime("%Y%m%d"),
        end_date=(start + timedelta(days=days)).strftime("%Y%m%d"),
    )
    return products, failed
