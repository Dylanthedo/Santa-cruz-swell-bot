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
    data = json.loads(raw)
    if data["type"] != "FeatureCollection" or not isinstance(data["features"], list):
        raise ValueError("Unexpected alert feed")
    incomplete = bool(data.get("pagination"))
    rows = []
    for feature in data["features"]:
        try:
            p = feature["properties"]
            event = p["event"]
            if (
                p["status"] != "Actual"
                or p["messageType"] not in {"Alert", "Update"}
                or event not in SIGNIFICANT
            ):
                incomplete = True
                continue
            rows.append(
                MarineForecast(
                    source="NWS alerts",
                    issued_at=instant(p["sent"]),
                    retrieved_at=retrieved,
                    valid_from=instant(p.get("onset") or p["effective"]),
                    valid_until=instant(p.get("ends") or p["expires"]),
                    hazards=(event,),
                )
            )
        except (TypeError, ValueError, KeyError, OverflowError):
            incomplete = True
    return rows, incomplete
