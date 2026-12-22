from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, WeatherDaily
from ..schemas import WeatherManualUpdate, WeatherOut
from ..security import require_roles
from ..services.weather import get_campus_location, sync_weather_open_meteo

router = APIRouter(prefix="/api/weather", tags=["Weather"])


@router.get("", response_model=list[WeatherOut])
def list_weather(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    if start_date is None:
        start_date = date.today() - timedelta(days=7)
    if end_date is None:
        end_date = date.today() + timedelta(days=7)
    return (
        db.query(WeatherDaily)
        .filter(WeatherDaily.weather_date >= start_date, WeatherDaily.weather_date <= end_date)
        .order_by(WeatherDaily.weather_date.asc())
        .all()
    )


@router.get("/location")
def weather_location(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    lat, lon, tz = get_campus_location(db)
    return {"latitude": lat, "longitude": lon, "timezone": tz}


@router.post("/sync")
def trigger_weather_sync(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    return sync_weather_open_meteo(db)


@router.put("/{weather_date}", response_model=WeatherOut)
def upsert_manual_weather(
    weather_date: date,
    payload: WeatherManualUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    existing = db.query(WeatherDaily).filter(WeatherDaily.weather_date == weather_date).first()
    now = datetime.now(timezone.utc)
    if existing:
        existing.temp_max_c = payload.temp_max_c
        existing.temp_min_c = payload.temp_min_c
        existing.temp_mean_c = payload.temp_mean_c
        existing.rainfall_mm = payload.rainfall_mm
        existing.source = "manual"
        existing.fetched_at = now
        row = existing
    else:
        row = WeatherDaily(
            weather_date=weather_date,
            temp_max_c=payload.temp_max_c,
            temp_min_c=payload.temp_min_c,
            temp_mean_c=payload.temp_mean_c,
            rainfall_mm=payload.rainfall_mm,
            source="manual",
            fetched_at=now,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return row
