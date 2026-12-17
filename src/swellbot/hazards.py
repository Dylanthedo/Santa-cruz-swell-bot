"""Point-filtered active alerts supply positive evidence only."""

import json
from datetime import datetime

from .models import MarineForecast
from .normalize import instant

SIGNIFICANT = {
    "Small Craft Advisory",
    "Gale Warning",
    "Storm Warning",
    "Special Marine Warning",
    "Hurricane Force Wind Warning",
    "Tsunami Warning",
    "Tsunami Advisory",
    "Dense Fog Advisory",
    "Hazardous Seas Warning",
    "High Surf Warning",
    "Tropical Storm Warning",
    "Hurricane Warning",
}


def alerts(raw: str, retrieved: datetime) -> tuple[list[MarineForecast], bool]:
    rows, bad = alert_pages([(raw, retrieved, "alerts")], None, retrieved)
    return rows, bad or bool(json.loads(raw).get("pagination"))


def _reference_ids(message: dict, sent: datetime) -> set[str]:
    """Validate the entire CAP operation before superseding any prior ID."""
    message_id = message["id"]
    refs = message["references"]
    if (
        not isinstance(message_id, str)
        or not message_id.strip()
        or not isinstance(refs, list)
        or not refs
    ):
        raise ValueError("Invalid CAP lifecycle message")
    ids = set()
    for ref in refs:
        key = ref["identifier"]
        if (
            not isinstance(key, str)
            or not key.strip()
            or key != key.strip()
            or key == message_id
        ):
            raise ValueError("Invalid CAP reference")
        if "sent" in ref and instant(ref["sent"]) >= sent:
            raise ValueError("Invalid CAP chronology")
        ids.add(key)
    return ids


def alert_pages(
    pages: list[tuple[str, datetime, str]], location: str | None, now: datetime
) -> tuple[list[MarineForecast], bool]:
    """Resolve explicit CAP references within a geographic query across pages."""
    incomplete = False
    rows = []
    replaced: dict[str, datetime] = {}
    for raw, retrieved, product in pages:
        data = json.loads(raw)
        if data["type"] != "FeatureCollection" or not isinstance(
            data["features"], list
        ):
            raise ValueError("Unexpected alert feed")
        for feature in data["features"]:
            try:
                p = feature["properties"]
                kind = p["messageType"]
                sent = instant(p["sent"])
                if (
                    p["status"] != "Actual"
                    or sent > retrieved
                    or kind not in {"Alert", "Update", "Cancel"}
                ):
                    incomplete = True
                    continue
                if product.startswith("zone_alerts") and "PZZ535" not in p.get(
                    "geocode", {}
                ).get("UGC", []):
                    incomplete = True
                    continue
                if kind != "Cancel":
                    event = p["event"]
                    if event not in SIGNIFICANT:
                        incomplete = True
                        continue
                    expires = instant(p["expires"])
                    end = instant(p["ends"]) if p.get("ends") else expires
                    row = MarineForecast(
                        source="NWS alerts",
                        location=location,
                        product=product,
                        issued_at=sent,
                        retrieved_at=retrieved,
                        valid_from=instant(p.get("onset") or p["effective"]),
                        valid_until=end,
                        hazards=(event,),
                    )
                    if expires > now and end > now:
                        rows.append((p.get("id"), row))
                    else:
                        incomplete = True
                        continue
                if kind in {"Cancel", "Update"}:
                    for key in _reference_ids(p, sent):
                        replaced[key] = max(sent, replaced.get(key, sent))
            except (AttributeError, TypeError, ValueError, KeyError, OverflowError):
                incomplete = True
    return [
        r
        for key, r in rows
        if not isinstance(key, str) or replaced.get(key, r.issued_at) <= r.issued_at
    ], incomplete


# Positive evidence only. An empty grid entry cannot certify future coverage.
GRID_EVENTS = {
    ("SC", "Y"): "Small Craft Advisory",
    ("GL", "W"): "Gale Warning",
    ("SR", "W"): "Storm Warning",
}


def grid_alerts(raw: str, retrieved: datetime) -> tuple[list[MarineForecast], bool]:
    from .normalize import interval

    props = json.loads(raw)["properties"]
    issued = instant(props["updateTime"])
    rows = []
    incomplete = False
    for item in props["hazards"]["values"]:
        try:
            start, end = interval(item["validTime"])
            if not isinstance(item["value"], list):
                raise ValueError
        except (TypeError, ValueError, KeyError, OverflowError, AttributeError):
            incomplete = True
            continue
        for code in item["value"]:
            try:
                event = GRID_EVENTS[code["phenomenon"], code["significance"]]
                rows.append(
                    MarineForecast(
                        source="NWS grid hazards",
                        issued_at=issued,
                        retrieved_at=retrieved,
                        valid_from=start,
                        valid_until=end,
                        hazards=(event,),
                    )
                )
            except (TypeError, ValueError, KeyError, OverflowError):
                incomplete = True
    return rows, incomplete


def empty_grid_intervals(raw: str) -> list[tuple[datetime, datetime]]:
    """Diagnostic coverage only. Never construct a clearance record."""
    from .normalize import interval

    spans = []
    for item in json.loads(raw)["properties"]["hazards"]["values"]:
        try:
            if item["value"] == []:
                spans.append(interval(item["validTime"]))
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
            continue
    return sorted(spans)


def covers(
    spans: list[tuple[datetime, datetime]], start: datetime, end: datetime
) -> bool:
    if start >= end:
        return False
    for left, right in sorted(spans):
        if left > start:
            return False
        start = max(start, right)
        if start >= end:
            return True
    return False
