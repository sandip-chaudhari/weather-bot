"""The weather source: Open-Meteo's geocoding and forecast APIs."""

from typing import Any, Literal

import httpx

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo's longest forecast, which is the Forecast window.
FORECAST_DAYS = 16

UnitSystem = Literal["imperial", "metric"]

UNIT_PARAMS: dict[UnitSystem, dict[str, str]] = {
    "imperial": {
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
    },
    "metric": {"temperature_unit": "celsius", "wind_speed_unit": "kmh", "precipitation_unit": "mm"},
}

CURRENT = ["temperature_2m", "precipitation", "weather_code", "wind_speed_10m"]
HOURLY = [
    "temperature_2m",
    "precipitation",
    "precipitation_probability",
    "weather_code",
    "wind_speed_10m",
]
DAILY = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "weather_code",
    "wind_speed_10m_max",
]


class OpenMeteo:
    """Looks up Places and forecasts from Open-Meteo, which needs no API key."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def find_place(self, name: str) -> dict[str, Any]:
        """The top geocoding match for a place name, or `found: False`."""
        response = await self._http.get(
            GEOCODING_URL, params={"name": name, "count": 1, "language": "en", "format": "json"}
        )
        response.raise_for_status()
        results = response.json().get("results") or []
        if not results:
            return {"found": False, "name": name}
        top = results[0]
        return {
            "found": True,
            "name": top["name"],
            "region": top.get("admin1"),
            "country": top.get("country"),
            "latitude": top["latitude"],
            "longitude": top["longitude"],
            "time_zone": top.get("timezone"),
        }

    async def get_forecast(
        self, latitude: float, longitude: float, units: UnitSystem
    ) -> dict[str, Any]:
        """Current conditions plus hourly and daily weather across the Forecast window.

        Times are local to the Place.
        """
        response = await self._http.get(
            FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": ",".join(CURRENT),
                "hourly": ",".join(HOURLY),
                "daily": ",".join(DAILY),
                "forecast_days": FORECAST_DAYS,
                "timezone": "auto",
                **UNIT_PARAMS[units],
            },
        )
        response.raise_for_status()
        forecast: dict[str, Any] = response.json()
        return forecast
