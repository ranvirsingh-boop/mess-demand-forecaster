from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from .config import PROJECT_ROOT, get_settings
from .models import (
    AppSetting,
    CalendarEvent,
    Dish,
    MealActual,
    MealDish,
    MealInstance,
    User,
    WeatherDaily,
    WeeklyMenuTemplate,
)
from .security import hash_password
from .services.cooking_sheet import MEAL_TYPES, compute_meal_schedule, ensure_meal_instance_from_template
from .services.forecasting import generate_forecasts_for_range, train_and_compare_models

logger = logging.getLogger(__name__)

# Dish catalog: (name, category, unit, is_raw_basis, portion_per_person, uptake_share, is_popular, is_special)
DISH_CATALOG = [
    ("Idli", "grain", "pcs", False, 3.0, 0.90, False, False),
    ("Sambar", "dal", "L", False, 0.15, 0.92, False, False),
    ("Coconut Chutney", "side", "kg", False, 0.04, 0.85, False, False),
    ("Tomato Chutney", "side", "kg", False, 0.04, 0.80, False, False),
    ("Filter Coffee", "beverage", "L", False, 0.16, 0.78, False, False),
    ("Masala Tea", "beverage", "L", False, 0.16, 0.85, False, False),
    ("Lemon Tea", "beverage", "L", False, 0.16, 0.65, False, False),
    ("Cold Coffee", "beverage", "L", False, 0.20, 0.90, True, False),
    ("Milk", "beverage", "L", False, 0.20, 0.62, False, False),
    ("Steamed Rice", "grain", "kg", True, 0.15, 0.90, False, False),
    ("Jeera Rice", "grain", "kg", True, 0.15, 0.92, False, False),
    ("Veg Pulao", "grain", "kg", True, 0.18, 0.90, False, False),
    ("Veg Biryani", "grain", "kg", True, 0.20, 0.96, True, True),
    ("Special Biryani", "grain", "kg", True, 0.22, 0.98, True, True),
    ("Fried Rice", "grain", "kg", True, 0.18, 0.92, True, False),
    ("Chapati", "roti", "pcs", False, 3.0, 0.85, False, False),
    ("Poori", "roti", "pcs", False, 4.0, 0.92, True, True),
    ("Aloo Paratha", "roti", "pcs", False, 2.0, 0.95, True, False),
    ("Dal Tadka", "dal", "kg", True, 0.06, 0.92, False, False),
    ("Dal Fry", "dal", "kg", True, 0.06, 0.92, False, False),
    ("Dal Makhani", "dal", "kg", True, 0.065, 0.95, True, True),
    ("Mixed Dal", "dal", "kg", True, 0.06, 0.88, False, False),
    ("Rasam", "dal", "L", False, 0.14, 0.78, False, False),
    ("Rajma Masala", "dal", "kg", True, 0.07, 0.90, True, False),
    ("Chana Masala", "dal", "kg", True, 0.07, 0.88, False, False),
    ("Aloo Gobi", "sabzi", "kg", True, 0.10, 0.78, False, False),
    ("Bhindi Fry", "sabzi", "kg", True, 0.09, 0.75, False, False),
    ("Cabbage Poriyal", "sabzi", "kg", True, 0.08, 0.70, False, False),
    ("Poriyal", "sabzi", "kg", True, 0.08, 0.72, False, False),
    ("Mixed Veg Sabzi", "sabzi", "kg", True, 0.10, 0.76, False, False),
    ("Paneer Butter Masala", "sabzi", "kg", True, 0.11, 0.95, True, True),
    ("Paneer Tikka Masala", "sabzi", "kg", True, 0.11, 0.96, True, True),
    ("Kadai Veg", "sabzi", "kg", True, 0.10, 0.82, False, False),
    ("Aloo Matar", "sabzi", "kg", True, 0.10, 0.80, False, False),
    ("Lauki Sabzi", "sabzi", "kg", True, 0.09, 0.65, False, False),
    ("Baingan Bharta", "sabzi", "kg", True, 0.09, 0.70, False, False),
    ("Aloo Bhaji", "sabzi", "kg", True, 0.12, 0.90, False, False),
    ("Gobi Manchurian", "sabzi", "kg", True, 0.11, 0.88, False, False),
    ("Veg Manchurian", "sabzi", "kg", True, 0.11, 0.92, True, False),
    ("Mirchi Salan", "side", "kg", False, 0.06, 0.75, False, False),
    ("Curd", "side", "kg", False, 0.08, 0.80, False, False),
    ("Raita", "side", "kg", False, 0.09, 0.85, False, False),
    ("Buttermilk", "beverage", "L", False, 0.20, 0.78, False, False),
    ("Papad", "side", "pcs", False, 1.0, 0.85, False, False),
    ("Pickle", "side", "kg", False, 0.015, 0.60, False, False),
    ("Pongal", "grain", "kg", True, 0.12, 0.88, True, False),
    ("Medu Vada", "snack", "pcs", False, 2.0, 0.90, True, False),
    ("Poha", "grain", "kg", True, 0.10, 0.82, False, False),
    ("Boiled Egg", "side", "pcs", False, 2.0, 0.65, False, False),
    ("Banana", "side", "pcs", False, 1.0, 0.78, False, False),
    ("Masala Dosa", "grain", "pcs", False, 2.0, 0.96, True, False),
    ("Upma", "grain", "kg", True, 0.10, 0.72, False, False),
    ("Kesari", "sweet", "kg", False, 0.06, 0.88, False, False),
    ("Halwa", "sweet", "kg", False, 0.07, 0.90, True, True),
    ("Gulab Jamun", "sweet", "pcs", False, 2.0, 0.95, True, True),
    ("Ice Cream", "sweet", "pcs", False, 1.0, 0.96, True, True),
    ("Payasam", "sweet", "L", False, 0.14, 0.92, True, True),
    ("Veg Puff", "snack", "pcs", False, 1.0, 0.85, False, False),
    ("Samosa", "snack", "pcs", False, 2.0, 0.94, True, False),
    ("Bread Pakoda", "snack", "pcs", False, 1.0, 0.82, False, False),
    ("Onion Pakoda", "snack", "kg", False, 0.08, 0.92, True, False),
    ("Masala Maggi", "snack", "kg", True, 0.08, 0.94, True, False),
    ("Grilled Sandwich", "snack", "pcs", False, 1.0, 0.92, True, False),
    ("Biscuits", "snack", "pcs", False, 4.0, 0.72, False, False),
]


def seed_settings(db: Session) -> None:
    settings = get_settings()
    defaults = [
        ("campus_name", settings.campus_name, "Campus display name"),
        ("campus_lat", str(settings.campus_lat) if settings.campus_lat is not None else "", "Latitude for Open-Meteo sync"),
        ("campus_lon", str(settings.campus_lon) if settings.campus_lon is not None else "", "Longitude for Open-Meteo sync"),
        ("campus_timezone", settings.campus_timezone, "IANA timezone for schedules & weather sync"),
        ("mess_capacity", str(settings.mess_capacity), "Total hostel residents served by this mess"),
        ("target_shortage_quantile", str(settings.target_shortage_quantile), "Residual quantile for safety buffer (e.g. 0.96 for <5% shortages)"),
        ("cutoff_hours_lunch", "4", "Hours before lunch when student opt-out closes"),
        ("cutoff_hours_snacks", "4", "Hours before snacks when student opt-out closes"),
        ("cutoff_hours_dinner", "4", "Hours before dinner when student opt-out closes"),
        ("cutoff_breakfast_prev_day_hour", "22", "Previous night hour (0-23) when breakfast opt-out closes"),
    ]
    for key, val, desc in defaults:
        if db.get(AppSetting, key) is None:
            db.add(AppSetting(key=key, value=val, description=desc))
    db.commit()


def seed_users(db: Session) -> None:
    demo_users = [
        ("admin@messpulse.in", "Arjun Nair (Admin)", "Admin@123", "admin"),
        ("manager@messpulse.in", "Priya Ramesh (Mess Manager)", "Manager@123", "manager"),
        ("kitchen@messpulse.in", "Karthik Vel (Kitchen Lead)", "Kitchen@123", "kitchen"),
        ("student@messpulse.in", "Ananya Sharma (Student)", "Student@123", "student"),
    ]
    for email, name, pw, role in demo_users:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(User(email=email, full_name=name, password_hash=hash_password(pw), role=role))
    db.commit()


def seed_dishes_and_templates(db: Session) -> dict[str, Dish]:
    dish_map: dict[str, Dish] = {}
    for name, cat, unit, is_raw, portion, uptake, pop, spec in DISH_CATALOG:
        existing = db.query(Dish).filter(Dish.name == name).first()
        if existing is None:
            existing = Dish(
                name=name,
                category=cat,
                unit=unit,
                is_raw_basis=is_raw,
                default_portion_per_person=portion,
                default_uptake_share=uptake,
                is_popular_flag=pop,
                is_special_flag=spec,
                is_active=True,
            )
            db.add(existing)
            db.flush()
        dish_map[name] = existing
    db.commit()

    # Load weekly menus from generator module so DB and synthetic dataset match exactly
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from ml.generate_synthetic_data import WEEKLY_MENUS

    if db.query(WeeklyMenuTemplate).count() == 0:
        for dow, meals in WEEKLY_MENUS.items():
            for meal_type, info in meals.items():
                for d_name in info["dishes"]:
                    dish = dish_map.get(d_name)
                    if dish:
                        db.add(WeeklyMenuTemplate(day_of_week=dow, meal_type=meal_type, dish_id=dish.id))
        db.commit()
    return dish_map


def seed_all_if_empty(db: Session) -> None:
    settings = get_settings()
    seed_settings(db)
    seed_users(db)
    dish_map = seed_dishes_and_templates(db)

    if not settings.auto_seed_demo_data:
        return
    if db.query(MealActual).count() > 0:
        return

    logger.info("Seeding 4-month clearly labeled synthetic dataset for VIT Chennai demo...")
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from ml.generate_synthetic_data import generate_dataset

    end_date = date.today() - timedelta(days=1)
    df, calendar = generate_dataset(end_date=end_date, num_days=120, seed=42)

    # Academic calendar events
    for ev_date, items in calendar.items():
        for ev_type, ev_name in items:
            db.add(CalendarEvent(event_date=ev_date, event_type=ev_type, name=ev_name))

    # Daily synthetic weather
    weather_dates_seen: set[date] = set()
    now = datetime.now(timezone.utc)
    for _, row in df.iterrows():
        s_date = date.fromisoformat(row["service_date"])
        if s_date not in weather_dates_seen:
            weather_dates_seen.add(s_date)
            db.add(
                WeatherDaily(
                    weather_date=s_date,
                    temp_max_c=float(row["temp_max_c"]),
                    temp_min_c=float(row["temp_min_c"]),
                    temp_mean_c=float(row["temp_mean_c"]),
                    rainfall_mm=float(row["rainfall_mm"]),
                    source="synthetic",
                    fetched_at=now,
                )
            )
    db.flush()

    kitchen_user = db.query(User).filter(User.role == "kitchen").first()

    # Historical meals + actuals (all explicitly flagged is_synthetic=True)
    for _, row in df.iterrows():
        s_date = date.fromisoformat(row["service_date"])
        mt = row["meal_type"]
        start_utc, cutoff_utc = compute_meal_schedule(db, s_date, mt)
        meal = MealInstance(
            service_date=s_date,
            meal_type=mt,
            scheduled_start_at=start_utc,
            opt_out_cutoff_at=cutoff_utc,
            status="completed",
            is_unusual_day=bool(row["is_unusual_day"]),
            unusual_reason=str(row["unusual_reason"]) or None,
            is_synthetic=True,
            synthetic_opt_out_count=int(row["opt_out_count"]),
            synthetic_avg_rating=float(row["avg_rating"]),
        )
        db.add(meal)
        db.flush()

        for d_name in [x.strip() for x in str(row["dish_names"]).split(";") if x.strip()]:
            dish = dish_map.get(d_name)
            if dish:
                db.add(
                    MealDish(
                        meal_instance_id=meal.id,
                        dish_id=dish.id,
                        portion_per_person=dish.default_portion_per_person,
                        uptake_share=dish.default_uptake_share,
                    )
                )

        db.add(
            MealActual(
                meal_instance_id=meal.id,
                actual_headcount=int(row["actual_headcount"]),
                total_prepared_kg=float(row["total_prepared_kg"]),
                unserved_leftover_kg=float(row["unserved_leftover_kg"]),
                plate_waste_kg=float(row["plate_waste_kg"]),
                ran_short=bool(row["ran_short"]),
                notes=str(row["unusual_reason"]) or None,
                logged_by_user_id=kitchen_user.id if kitchen_user else None,
                is_synthetic=True,
                logged_at=start_utc + timedelta(hours=2),
            )
        )

    db.commit()

    # Generate upcoming 7 days of planned meals from today
    today = date.today()
    for offset in range(8):
        d = today + timedelta(days=offset)
        for mt in MEAL_TYPES:
            ensure_meal_instance_from_template(db, d, mt, is_synthetic=False)
    db.commit()

    # Train models chronologically & populate forecasts for validation tail + upcoming 7 days
    try:
        train_and_compare_models(db)
        generate_forecasts_for_range(db, today - timedelta(days=24), today + timedelta(days=7), include_past=True)
        logger.info("Initial models trained and forecasts generated.")
    except Exception as exc:
        logger.warning("Initial model training failed (%s); fallback averages will be used.", exc)
