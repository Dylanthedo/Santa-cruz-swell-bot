"""Direct SC150 model samples, never interchangeable with the fishing point."""

import re
from datetime import UTC, datetime

from .models import MarineForecast
from .normalize import instant

MOP = "https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/model/MOP_alongshore/SC150_forecast.nc"
COLUMNS = "waveTime,waveTimeBounds,waveFlagPrimary,waveHs,waveTp,waveDp,metaLatitude,metaLongitude,metaWaterDepth"


def samples(
    metadata: str, ascii_data: str, retrieved: datetime
) -> list[MarineForecast]:
    def attribute(key: str) -> str:
        match = re.search(rf'String {key} "([^"]+)";', metadata)
        if not match:
            raise ValueError("missing CDIP metadata")
        return match[1]

    if "SC150_forecast.nc;" not in ascii_data or "SC150" not in attribute("title"):
        raise ValueError("wrong MOP site")
    for field, unit in {
        "waveTime": "seconds since 1970-01-01 00:00:00 UTC",
        "waveTimeBounds": "seconds since 1970-01-01 00:00:00 UTC",
        "waveHs": "meter",
        "waveTp": "second",
        "waveDp": "degreeT",
        "metaWaterDepth": "meter",
    }.items():
        if not re.search(rf'\b{field} \{{[^}}]*String units "{unit}";', metadata):
            raise ValueError("unsupported MOP units")
    issued = instant(attribute("date_created"))

    def scalar(key: str) -> float:
        match = re.search(rf"^{key}, (.+)$", ascii_data, re.M)
        if not match:
            raise ValueError("missing MOP coordinate")
        return float(match[1])

    if (scalar("metaLatitude"), scalar("metaLongitude")) != (
        36.94408,
        -122.02505,
    ) or not 15 <= scalar("metaWaterDepth") <= 15.1:
        raise ValueError("MOP geography changed")
    arrays = dict(re.findall(r"^(\w+)\[\d+\]\n([^\n]+)", ascii_data, re.M))
    bounds = re.findall(r"^\[(\d+)\], (\d+), (\d+)$", ascii_data, re.M)
    columns = [
        arrays[name].split(",")
        for name in ("waveTime", "waveFlagPrimary", "waveHs", "waveTp", "waveDp")
    ]
    records = []
    for i, ((index, a, b), stamp, qc, hs, tp, dp) in enumerate(
        zip(bounds, *columns, strict=True)
    ):
        start = datetime.fromtimestamp(int(a), UTC)
        end = datetime.fromtimestamp(int(b), UTC)
        if i != int(index) or not int(a) <= int(stamp) < int(b):
            raise ValueError("invalid MOP bounds")
        if int(qc) != 1:
            continue
        records.append(
            MarineForecast(
                source="CDIP",
                location="SC150",
                product="MOP forecast",
                issued_at=issued,
                retrieved_at=retrieved,
                valid_from=start,
                valid_until=end,
                wave_ft=float(hs) / 0.3048,
                peak_period_s=float(tp),
                peak_direction_deg=float(dp),
            )
        )
    if (
        not records
        or records[0].valid_from < instant(attribute("time_coverage_start"))
        or records[-1].valid_until > instant(attribute("time_coverage_end"))
    ):
        raise ValueError("inconsistent MOP snapshot")
    return records
