"""Direct SC150 model samples, never interchangeable with the fishing point."""

import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from .models import Measurement
from .normalize import instant

MOP = "https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/model/MOP_alongshore/SC150_forecast.nc"
COLUMNS = "waveTime,waveTimeBounds,waveFlagPrimary,waveHs,waveTp,waveDp,metaLatitude,metaLongitude,metaWaterDepth"


class ModelContext(BaseModel):
    source: Literal["CDIP"] = "CDIP"
    location: Literal["SC150"] = "SC150"
    product: Literal["MOP forecast"] = "MOP forecast"
    pairing: Literal["unverified context only"] = "unverified context only"
    metadata_created_at: AwareDatetime
    metadata_retrieved_at: AwareDatetime | None
    retrieved_at: AwareDatetime
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    wave_ft: Measurement
    peak_period_s: Measurement = Field(gt=0)
    peak_direction_deg: Measurement = Field(le=360)


def _attributes(metadata: str) -> dict[tuple[str, ...], list[str]]:
    """Index DAS strings by scope. Quoted text cannot introduce declarations."""
    scopes: list[str] = []
    attributes: dict[tuple[str, ...], list[str]] = {}
    declaration: list[str] = []
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[{};]|[^\s{};"]+', metadata):
        if token == "{":
            if len(declaration) != 1:
                raise ValueError("Invalid metadata block")
            scopes.append(declaration[0])
        elif token == "}":
            if declaration or not scopes:
                raise ValueError("Invalid metadata block")
            scopes.pop()
        elif token == ";":
            if len(declaration) >= 2:
                scope = scopes[1:] if scopes[:1] == ["Attributes"] else scopes
                key = (*scope, declaration[1])
                if declaration[1] in {
                    "units",
                    "title",
                    "date_created",
                    "time_coverage_start",
                    "time_coverage_end",
                }:
                    valid = (
                        len(declaration) == 3
                        and declaration[0] == "String"
                        and declaration[2].startswith('"')
                    )
                    attributes.setdefault(key, []).append(
                        declaration[2][1:-1] if valid else ""
                    )
        else:
            declaration.append(token)
            continue
        declaration = []
    if scopes or declaration:
        raise ValueError("Incomplete metadata")
    return attributes


def samples(
    metadata: str,
    ascii_data: str,
    retrieved: datetime,
    *,
    metadata_retrieved: datetime | None = None,
) -> list[ModelContext]:
    attributes = _attributes(metadata)
    global_scope = (
        ("NC_GLOBAL",) if any(k[0] == "NC_GLOBAL" for k in attributes) else ()
    )

    def attribute(key: str) -> str:
        values = attributes.get((*global_scope, key), [])
        if len(values) != 1 or not values[0] or (global_scope and (key,) in attributes):
            raise ValueError("Missing or ambiguous CDIP metadata")
        return values[0]

    datasets = re.findall(r"(?m)^[ \t]*(?:}[ \t]*)?([^\s;]+\.nc);[ \t]*$", ascii_data)
    sites = re.findall(r"\bSC[0-9]+\b", attribute("title"))
    if datasets != ["SC150_forecast.nc"] or sites != ["SC150"]:
        raise ValueError("wrong MOP site")
    for field, unit in {
        "waveTime": "seconds since 1970-01-01 00:00:00 UTC",
        "waveTimeBounds": "seconds since 1970-01-01 00:00:00 UTC",
        "waveHs": "meter",
        "waveTp": "second",
        "waveDp": "degreeT",
        "metaWaterDepth": "meter",
    }.items():
        if attributes.get((field, "units")) != [unit]:
            raise ValueError("unsupported MOP units")
    created = instant(attribute("date_created"))
    if created > retrieved or (
        metadata_retrieved is not None and created > metadata_retrieved
    ):
        raise ValueError("Metadata creation after retrieval")

    def scalar(key: str) -> float:
        matches = re.findall(rf"^[ \t]*{key}[ \t]*,([^\n]*)$", ascii_data, re.M)
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous MOP coordinate")
        return float(matches[0])

    if (scalar("metaLatitude"), scalar("metaLongitude")) != (
        36.94408,
        -122.02505,
    ) or not 15 <= scalar("metaWaterDepth") <= 15.1:
        raise ValueError("MOP geography changed")
    coverage_start = instant(attribute("time_coverage_start"))
    coverage_end = instant(attribute("time_coverage_end"))
    headers = re.findall(r"^waveTimeBounds\[(\d+)\]\[2\]$", ascii_data, re.M)
    bounds = re.findall(r"^\[(\d+)\], (\d+), (\d+)$", ascii_data, re.M)
    if headers != [str(len(bounds))]:
        raise ValueError("Invalid MOP bounds dimensions")
    columns = []
    for name in ("waveTime", "waveFlagPrimary", "waveHs", "waveTp", "waveDp"):
        matches = re.findall(rf"^{name}\[(\d+)\]\n([^\n]+)", ascii_data, re.M)
        if len(matches) != 1 or int(matches[0][0]) != len(bounds):
            raise ValueError("Invalid MOP array dimensions")
        columns.append(matches[0][1].split(","))
    previous_end = coverage_start
    records = []
    for i, ((index, a, b), stamp, qc, hs, tp, dp) in enumerate(
        zip(bounds, *columns, strict=True)
    ):
        start = datetime.fromtimestamp(int(a), UTC)
        end = datetime.fromtimestamp(int(b), UTC)
        if (
            i != int(index)
            or not previous_end <= start < end <= coverage_end
            or not int(a) <= int(stamp) < int(b)
        ):
            raise ValueError("invalid MOP bounds")
        previous_end = end
        if int(qc) != 1:
            continue
        records.append(
            ModelContext(
                metadata_created_at=created,
                metadata_retrieved_at=metadata_retrieved,
                retrieved_at=retrieved,
                valid_from=start,
                valid_until=end,
                wave_ft=float(hs) / 0.3048,
                peak_period_s=float(tp),
                peak_direction_deg=float(dp),
            )
        )
    if not records:
        raise ValueError("No usable MOP samples")
    return records


COVERAGE_LABEL = "SC150 context (model pairing unverified)"


def sample_coverage(
    start: datetime, end: datetime, spans: Iterable[tuple[datetime, datetime]]
) -> tuple[timedelta, timedelta, timedelta]:
    """Return covered, uncovered and largest uncovered durations in elapsed time."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("Aware window required")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if end <= start:
        raise ValueError("Invalid window")
    intervals = []
    for left, right in spans:
        if left.tzinfo is None or right.tzinfo is None:
            raise ValueError("Aware bounds required")
        left = max(start, left.astimezone(UTC))
        right = min(end, right.astimezone(UTC))
        if left < right:
            intervals.append((left, right))
    cursor = start
    missing = largest = timedelta()
    for left, right in sorted(intervals):
        if left > cursor:
            gap = left - cursor
            missing += gap
            largest = max(largest, gap)
        cursor = max(cursor, right)
    tail = end - cursor
    missing += tail
    return end - start - missing, missing, max(largest, tail)
