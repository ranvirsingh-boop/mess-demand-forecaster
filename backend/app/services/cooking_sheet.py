from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from ..models import AppSetting, Dish, Forecast, ManagerOverride, MealDish, MealInstance, WeeklyMenuTemplate

MEAL_TYPES = ("breakfast", "lunch", "snacks", "dinner")

# Standard Indian college mess timings (local time)
MEAL_START_TIMES = {
    "breakfast": time(7, 30),
    "lunch": time(12, 30),
    "snacks": time(16, 45),
    "dinner": time(19, 30),
}


def get_int_setting(db: Session, key: str, default: int) -> int:
    row = db.get(AppSetting, key)
    if row is None:
        return default
    try:
        return int(float(row.value))
    except ValueError:
        return default


def get_str_setting(db: Session, key: str, default: str) -> str:
    row = db.get(AppSetting, key)
    return row.value if row and row.value else default


def compute_meal_schedule(db: Session, service_date: date, meal_type: str) -> tuple[datetime, datetime]:
    """Compute UTC scheduled start time and opt-out cut-off based on configurable local settings."""
    tz_name = get_str_setting(db, "campus_timezone", "Asia/Kolkata")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")

    start_t = MEAL_START_TIMES[meal_type]
    local_start = datetime.combine(service_date, start_t, tzinfo=tz)

    if meal_type == "breakfast":
        prev_hour = get_int_setting(db, "cutoff_breakfast_prev_day_hour", 22)
        prev_day = service_date - timedelta(days=1)
        local_cutoff = datetime.combine(prev_day, time(max(0, min(23, prev_hour)), 0), tzinfo=tz)
    else:
        key = f"cutoff_hours_{meal_type}"
        hours_before = get_int_setting(db, key, 4)
        local_cutoff = local_start - timedelta(hours=max(1, hours_before))

    return local_start.astimezone(timezone.utc), local_cutoff.astimezone(timezone.utc)


def ensure_meal_instance_from_template(
    db: Session,
    service_date: date,
    meal_type: str,
    is_synthetic: bool = False,
) -> MealInstance:
    existing = (
        db.query(MealInstance)
        .filter(MealInstance.service_date == service_date, MealInstance.meal_type == meal_type)
        .first()
    )
    if existing:
        return existing

    start_utc, cutoff_utc = compute_meal_schedule(db, service_date, meal_type)
    meal = MealInstance(
        service_date=service_date,
        meal_type=meal_type,
        scheduled_start_at=start_utc,
        opt_out_cutoff_at=cutoff_utc,
        status="planned",
        is_synthetic=is_synthetic,
    )
    db.add(meal)
    db.flush()

    templates = (
        db.query(WeeklyMenuTemplate)
        .filter(
            WeeklyMenuTemplate.day_of_week == service_date.weekday(),
            WeeklyMenuTemplate.meal_type == meal_type,
        )
        .all()
    )
    for tpl in templates:
        dish: Dish = tpl.dish
        if dish and dish.is_active:
            db.add(
                MealDish(
                    meal_instance_id=meal.id,
                    dish_id=dish.id,
                    portion_per_person=tpl.portion_override if tpl.portion_override is not None else dish.default_portion_per_person,
                    uptake_share=tpl.uptake_override if tpl.uptake_override is not None else dish.default_uptake_share,
                )
            )
    db.flush()
    return meal


def calculate_cooking_sheet(db: Session, meal: MealInstance) -> dict:
    """Compute dish-level recommended quantities: planned_headcount × uptake_share × portion_per_person."""
    latest_forecast = (
        db.query(Forecast)
        .filter(Forecast.meal_instance_id == meal.id)
        .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
        .first()
    )
    latest_override = (
        db.query(ManagerOverride)
        .filter(ManagerOverride.meal_instance_id == meal.id)
        .order_by(ManagerOverride.created_at.desc(), ManagerOverride.id.desc())
        .first()
    )

    if latest_forecast is not None:
        predicted = latest_forecast.predicted_headcount
        r_low = latest_forecast.range_low
        r_high = latest_forecast.range_high
        planned = latest_forecast.planned_headcount
        pred_source = latest_forecast.prediction_source
        opt_out_count = latest_forecast.opt_out_count_snapshot
    else:
        predicted = 300.0
        r_low = 270.0
        r_high = 330.0
        planned = 320
        pred_source = "fallback_avg"
        opt_out_count = meal.synthetic_opt_out_count or 0

    effective_planned = latest_override.override_headcount if latest_override else planned
    override_reason = latest_override.reason if latest_override else None

    items = []
    for md in meal.dishes:
        dish = md.dish
        raw_qty = effective_planned * md.uptake_share * md.portion_per_person
        if dish.unit == "pcs":
            rec_qty = float(round(raw_qty))
        else:
            rec_qty = round(raw_qty, 2)
        items.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "category": dish.category,
                "unit": dish.unit,
                "is_raw_basis": dish.is_raw_basis,
                "portion_per_person": md.portion_per_person,
                "uptake_share": md.uptake_share,
                "recommended_quantity": rec_qty,
            }
        )

    return {
        "meal_instance_id": meal.id,
        "service_date": meal.service_date,
        "meal_type": meal.meal_type,
        "prediction_source": pred_source,
        "predicted_headcount": round(predicted, 1),
        "range_low": round(r_low, 1),
        "range_high": round(r_high, 1),
        "planned_headcount": planned,
        "effective_planned_headcount": effective_planned,
        "override_reason": override_reason,
        "opt_out_count": opt_out_count,
        "items": items,
    }
