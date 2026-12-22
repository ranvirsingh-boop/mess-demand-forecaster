from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from ..models import Dish, MealActual, MealDish, MealInstance, WeatherDaily
from .cooking_sheet import MEAL_TYPES, ensure_meal_instance_from_template

REQUIRED_COLUMNS = {
    "service_date",
    "meal_type",
    "actual_headcount",
    "total_prepared_kg",
    "unserved_leftover_kg",
    "plate_waste_kg",
}


def _parse_bool(value: str | None) -> bool:
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def process_csv_import(
    db: Session,
    content_bytes: bytes,
    user_id: int | None,
    dry_run: bool = True,
) -> dict:
    """Validate and optionally commit historical mess meal records from CSV (FR4)."""
    try:
        text = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"ok": False, "errors": ["File must be UTF-8 encoded CSV"], "valid_rows": 0, "imported_rows": 0, "updated_rows": 0, "preview": []}

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"ok": False, "errors": ["CSV file is empty or missing headers"], "valid_rows": 0, "imported_rows": 0, "updated_rows": 0, "preview": []}

    headers = {h.strip() for h in reader.fieldnames if h}
    missing = sorted(REQUIRED_COLUMNS - headers)
    if missing:
        return {
            "ok": False,
            "errors": [f"Missing required columns: {', '.join(missing)}"],
            "valid_rows": 0,
            "imported_rows": 0,
            "updated_rows": 0,
            "preview": [],
        }

    errors: list[str] = []
    parsed_rows: list[dict] = []

    for row_num, raw in enumerate(reader, start=2):
        try:
            d_str = (raw.get("service_date") or "").strip()
            s_date = date.fromisoformat(d_str)
            meal_type = (raw.get("meal_type") or "").strip().lower()
            if meal_type not in MEAL_TYPES:
                raise ValueError(f"Invalid meal_type '{meal_type}' (must be one of {', '.join(MEAL_TYPES)})")

            hc = int(float(raw["actual_headcount"]))
            prepared = float(raw["total_prepared_kg"])
            unserved = float(raw["unserved_leftover_kg"])
            plate = float(raw["plate_waste_kg"])
            if hc < 0 or prepared < 0 or unserved < 0 or plate < 0:
                raise ValueError("Headcount and weights must be non-negative")

            ran_short = _parse_bool(raw.get("ran_short"))
            is_unusual = _parse_bool(raw.get("is_unusual_day"))
            notes = (raw.get("notes") or raw.get("unusual_reason") or "").strip() or None

            temp_mean = float(raw["temp_mean_c"]) if (raw.get("temp_mean_c") or "").strip() else None
            rainfall = float(raw["rainfall_mm"]) if (raw.get("rainfall_mm") or "").strip() else None
            opt_outs = int(float(raw["opt_out_count"])) if (raw.get("opt_out_count") or "").strip() else None
            dish_names_raw = (raw.get("dish_names") or "").strip()
            dish_names = [x.strip() for x in dish_names_raw.split(";") if x.strip()] if dish_names_raw else []
            is_syn = _parse_bool(raw.get("is_synthetic"))

            parsed_rows.append(
                {
                    "service_date": s_date,
                    "meal_type": meal_type,
                    "actual_headcount": hc,
                    "total_prepared_kg": prepared,
                    "unserved_leftover_kg": unserved,
                    "plate_waste_kg": plate,
                    "ran_short": ran_short,
                    "is_unusual_day": is_unusual,
                    "notes": notes,
                    "temp_mean_c": temp_mean,
                    "rainfall_mm": rainfall,
                    "opt_out_count": opt_outs,
                    "dish_names": dish_names,
                    "is_synthetic": is_syn,
                }
            )
        except Exception as exc:
            errors.append(f"Row {row_num}: {exc}")

    imported = 0
    updated = 0
    if not dry_run and parsed_rows:
        dish_cache = {d.name.lower(): d for d in db.query(Dish).all()}
        now = datetime.now(timezone.utc)
        for item in parsed_rows:
            meal = ensure_meal_instance_from_template(db, item["service_date"], item["meal_type"], is_synthetic=item["is_synthetic"])
            meal.status = "completed"
            meal.is_unusual_day = item["is_unusual_day"]
            if item["notes"] and item["is_unusual_day"]:
                meal.unusual_reason = item["notes"]
            if item["opt_out_count"] is not None:
                meal.synthetic_opt_out_count = item["opt_out_count"]

            if item["dish_names"]:
                existing_dish_ids = {md.dish_id for md in meal.dishes}
                for d_name in item["dish_names"]:
                    dish = dish_cache.get(d_name.lower())
                    if dish and dish.id not in existing_dish_ids:
                        db.add(
                            MealDish(
                                meal_instance_id=meal.id,
                                dish_id=dish.id,
                                portion_per_person=dish.default_portion_per_person,
                                uptake_share=dish.default_uptake_share,
                            )
                        )
                        existing_dish_ids.add(dish.id)

            existing_actual = db.query(MealActual).filter(MealActual.meal_instance_id == meal.id).first()
            if existing_actual:
                existing_actual.actual_headcount = item["actual_headcount"]
                existing_actual.total_prepared_kg = item["total_prepared_kg"]
                existing_actual.unserved_leftover_kg = item["unserved_leftover_kg"]
                existing_actual.plate_waste_kg = item["plate_waste_kg"]
                existing_actual.ran_short = item["ran_short"]
                existing_actual.notes = item["notes"]
                existing_actual.logged_by_user_id = user_id
                existing_actual.logged_at = now
                updated += 1
            else:
                db.add(
                    MealActual(
                        meal_instance_id=meal.id,
                        actual_headcount=item["actual_headcount"],
                        total_prepared_kg=item["total_prepared_kg"],
                        unserved_leftover_kg=item["unserved_leftover_kg"],
                        plate_waste_kg=item["plate_waste_kg"],
                        ran_short=item["ran_short"],
                        notes=item["notes"],
                        logged_by_user_id=user_id,
                        is_synthetic=item["is_synthetic"],
                        logged_at=now,
                    )
                )
                imported += 1

            if item["temp_mean_c"] is not None:
                w = db.query(WeatherDaily).filter(WeatherDaily.weather_date == item["service_date"]).first()
                if not w:
                    db.add(
                        WeatherDaily(
                            weather_date=item["service_date"],
                            temp_mean_c=item["temp_mean_c"],
                            rainfall_mm=item["rainfall_mm"] or 0.0,
                            source="csv",
                            fetched_at=now,
                        )
                    )

        db.commit()

    preview = [
        {**r, "service_date": r["service_date"].isoformat()}
        for r in parsed_rows[:10]
    ]
    return {
        "ok": len(errors) == 0,
        "dry_run": dry_run,
        "valid_rows": len(parsed_rows),
        "imported_rows": imported,
        "updated_rows": updated,
        "error_count": len(errors),
        "errors": errors[:25],
        "preview": preview,
    }
