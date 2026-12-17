"""Read-only public products. No default fishing coordinates."""

from datetime import date, timedelta
from time import sleep
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    latitude: float = Field(ge=-90, le=90, strict=True)
    longitude: float = Field(ge=-180, le=180, strict=True)

    @property
    def key(self) -> str:
        return f"{self.latitude},{self.longitude}"


NWS = "https://api.weather.gov"
BUOYS = {"ndbc": "46042", "cdip": "46236"}


def read(client: httpx.Client, url: str, **params: str) -> str:
    for attempt in range(2):
        try:
            response = client.get(
                url, params=params, timeout=12, follow_redirects=False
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
    client: httpx.Client, point: Point, start: date, days: int
) -> tuple[dict[str, str], list[str]]:
    import json

    products = {}
    failed = []
    for name, station in BUOYS.items():
        try:
            products[name] = read(
                client, f"https://www.ndbc.noaa.gov/data/realtime2/{station}.txt"
            )
        except httpx.HTTPError:
            failed.append(name)
    try:
        products["tides"] = read(
            client,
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
    except httpx.HTTPError:
        failed.append("tides")
    try:
        products["alerts"] = read(client, NWS + "/alerts/active", point=point.key)
    except httpx.HTTPError:
        failed.append("alerts")
    try:
        products["point"] = read(client, NWS + "/points/" + point.key)
        grid = json.loads(products["point"])["properties"]["forecastGridData"]
        if (
            not isinstance(grid, str)
            or not grid.startswith(NWS + "/gridpoints/")
            or urlsplit(grid).query
        ):
            raise ValueError
        products["grid"] = read(client, grid)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        failed.append("grid")
    return products, failed
