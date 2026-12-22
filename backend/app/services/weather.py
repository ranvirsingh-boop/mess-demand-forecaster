from __future__ import annotations

import logging
from datetime import date, datetime, timezone

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AppSetting, WeatherDaily

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


def _get_setting(db: Session, key: str, default: str | None = None) -> str | None:
    row = db.get(AppSetting, key)
    return row.value if row and row.value != "" else default


def get_campus_location(db: Session) -> tuple[float | None, float | None, str]:
    settings = get_settings()
    lat_str = _get_setting(db, "campus_lat", str(settings.campus_lat) if settings.campus_lat is not None else None)
    lon_str = _get_setting(db, "campus_lon", str(settings.campus_lon) if settings.campus_lon is not None else None)
    tz = _get_setting(db, "campus_timezone", settings.campus_timezone) or "Asia/Kolkata"
    try:
        lat = float(lat_str) if lat_str is not None else None
        lon = float(lon_str) if lon_str is not None else None
    except ValueError:
        return None, None, tz
    return lat, lon, tz


def sync_weather_open_meteo(db: Session, past_days: int = 2, forecast_days: int = 8) -> dict:
    """Fetch daily temperature & rainfall from Open-Meteo for the configured campus location.

    Gracefully returns a status dict without raising if coordinates are unset or network fails.
    """
    lat, lon, tz = get_campus_location(db)
    if lat is None or lon is None:
        logger.warning("Open-Meteo sync skipped: campus coordinates are not configured.")
        return {"ok": False, "synced_days": 0, "message": "Campus coordinates not configured"}

    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum",
        "timezone": tz,
        "past_days": past_days,
        "forecast_days": forecast_days,
    }

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(OPEN_METEO_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("Open-Meteo sync failed (%s); retaining existing weather records.", exc)
        return {"ok": False, "synced_days": 0, "message": f"Weather fetch failed: {exc}"}

    daily = payload.get("daily", {})
    dates = daily.get("time", [])
    t_max = daily.get("temperature_2m_max", [])
    t_min = daily.get("temperature_2m_min", [])
    t_mean = daily.get("temperature_2m_mean", [])
    rain = daily.get("precipitation_sum", [])

    synced = 0
    now = datetime.now(timezone.utc)
    for i, d_str in enumerate(dates):
        w_date = date.fromisoformat(d_str)
        mx = float(t_max[i]) if i < len(t_max) and t_max[i] is not None else None
        mn = float(t_min[i]) if i < len(t_min) and t_min[i] is not None else None
        if i < len(t_mean) and t_mean[i] is not None:
            mean_val = float(t_mean[i])
        elif mx is not None and mn is not None:
            mean_val = round((mx + mn) / 2.0, 1)
        else:
            continue
        rain_val = float(rain[i]) if i < len(rain) and rain[i] is not None else 0.0

        existing = db.query(WeatherDaily).filter(WeatherDaily.weather_date == w_date).first()
        if existing:
            # Never overwrite manual corrections unless source is already open_meteo or synthetic
            if existing.source != "manual":
                existing.temp_max_c = mx
                existing.temp_min_c = mn
                existing.temp_mean_c = mean_val
                existing.rainfall_mm = rain_val
                existing.source = "open_meteo"
                existing.fetched_at = now
                synced += 1
        else:
            db.add(
                WeatherDaily(
                    weather_date=w_date,
                    temp_max_c=mx,
                    temp_min_c=mn,
                    temp_mean_c=mean_val,
                    rainfall_mm=rain_val,
                    source="open_meteo",
                    fetched_at=now,
                )
            )
            synced += 1

    db.commit()
    return {
        "ok": True,
        "synced_days": synced,
        "latitude": lat,
        "longitude": lon,
        "timezone": tz,
        "message": f"Synced {synced} daily weather records from Open-Meteo",
    }
