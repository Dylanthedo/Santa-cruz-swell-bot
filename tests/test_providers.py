from datetime import date

import httpx
import pytest

from swellbot.providers import NWS, Point, collect


@pytest.mark.parametrize(
    "grid", [NWS + "/gridpoints/TEST/1,1", "https://example.invalid/grid"]
)
def test_discovery_and_isolation(grid: str) -> None:
    def send(request: httpx.Request) -> httpx.Response:
        assert request.url.host != "example.invalid"
        if "/points/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "geometry": {"type": "Point", "coordinates": [0, 0]},
                    "properties": {"forecastGridData": grid},
                },
            )
        if "46042" in request.url.path:
            return httpx.Response(404)
        return httpx.Response(200, text="{}")

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        products, failed = collect(
            client, Point(latitude=0, longitude=0), date(2026, 1, 1), 7
        )
    assert {"cdip", "tides", "alerts"} <= products.keys()
    assert "ndbc" in failed
    assert ("grid" in products) == grid.startswith(NWS)
