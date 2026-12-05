from __future__ import annotations

from typing import Any, List

from src.app.core.http import create_http_client

OPENMETEO_URL = "https://api.open-meteo.com/v1/forecast"
RAIN_CODES = {51, 52, 53, 54, 55, 56, 57, 61, 62, 63, 64, 65, 66, 67, 80, 81, 82}


class WeatherImporter:
    """Импортер погодных задач из Open-Meteo API."""

    async def fetch_raw(self, lat: float, lon: float, days: int = 3) -> dict:
        params = {
            "latitude": lat,
            "longitude": lon,
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "forecast_days": days,
            "timezone": "auto",
        }
        async with create_http_client() as client:
            resp = await client.get(OPENMETEO_URL, params=params)
            resp.raise_for_status()
            return resp.json()

    def normalize(
        self,
        raw: dict,
        lat: float,
        lon: float,
        hot_from: float = 25.0,
        cold_to: float = 0.0,
        **kwargs,
    ) -> List[dict[str, Any]]:
        tasks: List[dict] = []
        daily = raw.get("daily") if isinstance(raw, dict) else None
        if not isinstance(daily, dict) or not isinstance(daily.get("time"), list):
            raise ValueError("Invalid forecast payload")

        dates = daily["time"]
        codes = daily.get("weather_code", daily.get("weathercode", []))
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])
        if any(not isinstance(values, list) for values in (codes, temps_max, temps_min)):
            raise ValueError("Invalid daily forecast values")

        # приведение lat/lon к читаемому виду — ограничим 4 знаками после запятой, чтобы id были компактными
        lat_s = f"{lat:.4f}"
        lon_s = f"{lon:.4f}"

        for i, date_str in enumerate(dates):
            # Проверка осадков
            code = codes[i] if i < len(codes) else None
            if isinstance(code, int) and code in RAIN_CODES:
                tasks.append({
                    "title": "Взять зонт",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_s}_{lon_s}_{date_str}_rain"},
                })

            # Жара
            tmax = temps_max[i] if i < len(temps_max) else None
            if tmax is not None and isinstance(tmax, (int, float)) and tmax >= hot_from:
                tasks.append({
                    "title": "Пить больше воды",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_s}_{lon_s}_{date_str}_hot"},
                })

            # Холод
            tmin = temps_min[i] if i < len(temps_min) else None
            if tmin is not None and isinstance(tmin, (int, float)) and tmin <= cold_to:
                tasks.append({
                    "title": "Тёплая одежда",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_s}_{lon_s}_{date_str}_cold"},
                })

        return tasks
