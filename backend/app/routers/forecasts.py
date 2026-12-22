from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import (
    CalendarEvent,
    Forecast,
    ManagerOverride,
    MealDish,
    MealInstance,
    ModelRun,
    StudentOptOut,
    User,
    WeatherDaily,
)
from ..schemas import CookingSheetOut, ForecastOut, ModelRunOut, OverrideOut, OverrideRequest
from ..security import require_roles
from ..services.cooking_sheet import MEAL_TYPES, calculate_cooking_sheet, ensure_meal_instance_from_template
from ..services.forecasting import generate_forecasts_for_range, train_and_compare_models

router = APIRouter(prefix="/api/forecasts", tags=["Forecasts & Models"])


@router.get("", response_model=list[ForecastOut])
def list_forecasts(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    if start_date is None:
        start_date = date.today()
    if end_date is None:
        end_date = date.today() if current_user.role == "kitchen" else date.today() + timedelta(days=6)

    meals = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.actual))
        .filter(MealInstance.service_date >= start_date, MealInstance.service_date <= end_date)
        .all()
    )
    order = {mt: i for i, mt in enumerate(MEAL_TYPES)}
    meals.sort(key=lambda m: (m.service_date, order.get(m.meal_type, 99)))

    if not meals:
        return []

    meal_ids = [m.id for m in meals]

    # Latest forecast per meal
    forecasts_all = (
        db.query(Forecast)
        .options(joinedload(Forecast.model_run))
        .filter(Forecast.meal_instance_id.in_(meal_ids))
        .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
        .all()
    )
    latest_forecast_map: dict[int, Forecast] = {}
    for f in forecasts_all:
        latest_forecast_map.setdefault(f.meal_instance_id, f)

    # Latest override per meal
    overrides_all = (
        db.query(ManagerOverride)
        .options(joinedload(ManagerOverride.manager))
        .filter(ManagerOverride.meal_instance_id.in_(meal_ids))
        .order_by(ManagerOverride.created_at.desc(), ManagerOverride.id.desc())
        .all()
    )
    latest_override_map: dict[int, ManagerOverride] = {}
    for ov in overrides_all:
        latest_override_map.setdefault(ov.meal_instance_id, ov)

    # Aggregate opt-out counts
    opt_counts = {
        mid: int(cnt)
        for mid, cnt in db.query(StudentOptOut.meal_instance_id, func.count(StudentOptOut.id))
        .filter(StudentOptOut.meal_instance_id.in_(meal_ids), StudentOptOut.is_skipped.is_(True))
        .group_by(StudentOptOut.meal_instance_id)
        .all()
    }

    weather_map = {
        w.weather_date: w
        for w in db.query(WeatherDaily)
        .filter(WeatherDaily.weather_date >= start_date, WeatherDaily.weather_date <= end_date)
        .all()
    }
    cal_map: dict[date, list[str]] = {}
    for ev in (
        db.query(CalendarEvent)
        .filter(CalendarEvent.event_date >= start_date, CalendarEvent.event_date <= end_date)
        .all()
    ):
        cal_map.setdefault(ev.event_date, []).append(f"{ev.event_type}: {ev.name}")

    results: list[ForecastOut] = []
    for m in meals:
        f = latest_forecast_map.get(m.id)
        if f is None:
            continue
        ov = latest_override_map.get(m.id)
        ov_out = (
            OverrideOut(
                id=ov.id,
                meal_instance_id=ov.meal_instance_id,
                original_planned_headcount=ov.original_planned_headcount,
                override_headcount=ov.override_headcount,
                reason=ov.reason,
                manager_name=ov.manager.full_name if ov.manager else None,
                created_at=ov.created_at,
            )
            if ov
            else None
        )
        w = weather_map.get(m.service_date)
        real_opt = opt_counts.get(m.id, 0)
        opt_snap = real_opt if real_opt > 0 else f.opt_out_count_snapshot

        results.append(
            ForecastOut(
                id=f.id,
                meal_instance_id=m.id,
                service_date=m.service_date,
                meal_type=m.meal_type,
                prediction_source=f.prediction_source,
                model_name=f.model_run.model_name if f.model_run else "fallback_avg",
                predicted_headcount=f.predicted_headcount,
                range_low=f.range_low,
                range_high=f.range_high,
                safety_buffer_headcount=f.safety_buffer_headcount,
                planned_headcount=f.planned_headcount,
                effective_planned_headcount=ov.override_headcount if ov else f.planned_headcount,
                opt_out_count_snapshot=opt_snap,
                weather_temp_mean_c=w.temp_mean_c if w else None,
                weather_rainfall_mm=w.rainfall_mm if w else None,
                calendar_tags=cal_map.get(m.service_date, []),
                override=ov_out,
                generated_at=f.generated_at,
                actual_headcount=m.actual.actual_headcount if m.actual else None,
            )
        )
    return results


@router.post("/generate")
def generate_forecasts(
    start_date: date | None = Query(default=None),
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    s = start_date or date.today()
    e = s + timedelta(days=days - 1)
    for offset in range(days):
        d = s + timedelta(days=offset)
        for mt in MEAL_TYPES:
            ensure_meal_instance_from_template(db, d, mt, is_synthetic=False)
    db.commit()

    created = generate_forecasts_for_range(db, s, e, include_past=True)
    return {"ok": True, "generated_count": len(created), "start_date": s.isoformat(), "end_date": e.isoformat()}


@router.get("/{meal_id}/cooking-sheet", response_model=CookingSheetOut)
def get_cooking_sheet(
    meal_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    meal = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.dishes).joinedload(MealDish.dish))
        .filter(MealInstance.id == meal_id)
        .first()
    )
    if not meal:
        raise HTTPException(status_code=404, detail="Meal instance not found")
    return calculate_cooking_sheet(db, meal)


@router.post("/{meal_id}/override", response_model=OverrideOut)
def override_forecast(
    meal_id: int,
    payload: OverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    meal = db.get(MealInstance, meal_id)
    if not meal:
        raise HTTPException(status_code=404, detail="Meal instance not found")

    latest_f = (
        db.query(Forecast)
        .filter(Forecast.meal_instance_id == meal.id)
        .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
        .first()
    )
    original_planned = latest_f.planned_headcount if latest_f else 0

    ov = ManagerOverride(
        meal_instance_id=meal.id,
        manager_user_id=current_user.id,
        original_planned_headcount=original_planned,
        override_headcount=payload.override_headcount,
        reason=payload.reason.strip(),
    )
    db.add(ov)
    db.commit()
    db.refresh(ov)
    return OverrideOut(
        id=ov.id,
        meal_instance_id=ov.meal_instance_id,
        original_planned_headcount=ov.original_planned_headcount,
        override_headcount=ov.override_headcount,
        reason=ov.reason,
        manager_name=current_user.full_name,
        created_at=ov.created_at,
    )


@router.post("/retrain", response_model=list[ModelRunOut])
def trigger_retrain(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    try:
        runs = train_and_compare_models(db)
        today = date.today()
        generate_forecasts_for_range(db, today, today + timedelta(days=7), include_past=True)
        return runs
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/models", response_model=list[ModelRunOut])
def list_models(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    return db.query(ModelRun).order_by(ModelRun.trained_at.desc(), ModelRun.is_active.desc()).all()
