from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, timedelta

import numpy as np
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Forecast, MealActual, MealDish, MealInstance, ModelRun, User
from ..security import require_roles

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(
    days: int = Query(default=30, ge=7, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    actuals = (
        db.query(MealActual)
        .join(MealInstance, MealActual.meal_instance_id == MealInstance.id)
        .options(joinedload(MealActual.meal_instance))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .all()
    )

    total_meals = len(actuals)
    has_synthetic = any(a.is_synthetic for a in actuals)
    total_diners = sum(a.actual_headcount for a in actuals)
    total_prepared = sum(a.total_prepared_kg for a in actuals)
    total_unserved = sum(a.unserved_leftover_kg for a in actuals)
    total_plate = sum(a.plate_waste_kg for a in actuals)
    shortages = sum(1 for a in actuals if a.ran_short)

    active_model = (
        db.query(ModelRun)
        .filter(ModelRun.is_active.is_(True))
        .order_by(ModelRun.trained_at.desc())
        .first()
    )
    baseline_model = None
    if active_model:
        baseline_model = (
            db.query(ModelRun)
            .filter(
                ModelRun.model_name == "baseline_last_week",
                ModelRun.version_tag == active_model.version_tag,
            )
            .first()
        )

    mae_improvement = None
    if active_model and baseline_model and baseline_model.mae > 0:
        mae_improvement = round((baseline_model.mae - active_model.mae) / baseline_model.mae * 100.0, 1)

    return {
        "period_days": days,
        "total_meals_logged": total_meals,
        "total_diners_served": total_diners,
        "total_prepared_kg": round(total_prepared, 1),
        "total_unserved_kg": round(total_unserved, 1),
        "total_plate_waste_kg": round(total_plate, 1),
        "total_waste_kg": round(total_unserved + total_plate, 1),
        "unserved_per_diner_g": round((total_unserved / total_diners * 1000.0), 1) if total_diners else 0.0,
        "plate_waste_per_diner_g": round((total_plate / total_diners * 1000.0), 1) if total_diners else 0.0,
        "shortage_rate_pct": round((shortages / total_meals * 100.0), 1) if total_meals else 0.0,
        "has_synthetic_data": has_synthetic,
        "active_model": {
            "model_name": active_model.model_name,
            "version_tag": active_model.version_tag,
            "mae": active_model.mae,
            "rmse": active_model.rmse,
            "mape": active_model.mape,
            "shortage_rate": active_model.shortage_rate,
            "baseline_mae": baseline_model.mae if baseline_model else None,
            "mae_improvement_vs_baseline_pct": mae_improvement,
        }
        if active_model
        else None,
    }


@router.get("/waste-trends")
def waste_trends(
    days: int = Query(default=30, ge=7, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    actuals = (
        db.query(MealActual)
        .join(MealInstance, MealActual.meal_instance_id == MealInstance.id)
        .options(joinedload(MealActual.meal_instance))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .all()
    )

    by_day: dict[date, dict] = {}
    by_meal: dict[str, dict] = defaultdict(lambda: {"unserved_kg": 0.0, "plate_kg": 0.0, "diners": 0, "meals": 0})
    by_dow: dict[int, dict] = defaultdict(lambda: {"unserved_kg": 0.0, "plate_kg": 0.0, "diners": 0, "meals": 0})

    for a in actuals:
        d = a.meal_instance.service_date
        mt = a.meal_instance.meal_type
        dow = d.weekday()
        slot = by_day.setdefault(
            d,
            {"date": d.isoformat(), "unserved_kg": 0.0, "plate_waste_kg": 0.0, "diners": 0, "prepared_kg": 0.0},
        )
        slot["unserved_kg"] += a.unserved_leftover_kg
        slot["plate_waste_kg"] += a.plate_waste_kg
        slot["diners"] += a.actual_headcount
        slot["prepared_kg"] += a.total_prepared_kg

        by_meal[mt]["unserved_kg"] += a.unserved_leftover_kg
        by_meal[mt]["plate_kg"] += a.plate_waste_kg
        by_meal[mt]["diners"] += a.actual_headcount
        by_meal[mt]["meals"] += 1

        by_dow[dow]["unserved_kg"] += a.unserved_leftover_kg
        by_dow[dow]["plate_kg"] += a.plate_waste_kg
        by_dow[dow]["diners"] += a.actual_headcount
        by_dow[dow]["meals"] += 1

    daily = []
    for d in sorted(by_day.keys()):
        v = by_day[d]
        diners = v["diners"] or 1
        daily.append(
            {
                "date": v["date"],
                "unserved_kg": round(v["unserved_kg"], 2),
                "plate_waste_kg": round(v["plate_waste_kg"], 2),
                "total_waste_kg": round(v["unserved_kg"] + v["plate_waste_kg"], 2),
                "waste_per_diner_g": round((v["unserved_kg"] + v["plate_waste_kg"]) / diners * 1000.0, 1),
                "diners": v["diners"],
            }
        )

    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    by_day_of_week = [
        {
            "day": day_names[dow],
            "avg_unserved_kg": round(v["unserved_kg"] / max(1, v["meals"]), 2),
            "avg_plate_waste_kg": round(v["plate_kg"] / max(1, v["meals"]), 2),
            "waste_per_diner_g": round((v["unserved_kg"] + v["plate_kg"]) / max(1, v["diners"]) * 1000.0, 1),
        }
        for dow in range(7)
        if (v := by_dow.get(dow))
    ]

    by_meal_type = [
        {
            "meal_type": mt,
            "avg_unserved_kg": round(by_meal[mt]["unserved_kg"] / max(1, by_meal[mt]["meals"]), 2),
            "avg_plate_waste_kg": round(by_meal[mt]["plate_kg"] / max(1, by_meal[mt]["meals"]), 2),
            "waste_per_diner_g": round(
                (by_meal[mt]["unserved_kg"] + by_meal[mt]["plate_kg"]) / max(1, by_meal[mt]["diners"]) * 1000.0, 1
            ),
        }
        for mt in ("breakfast", "lunch", "snacks", "dinner")
        if mt in by_meal
    ]

    return {"daily": daily, "by_meal_type": by_meal_type, "by_day_of_week": by_day_of_week}


@router.get("/top-wasted-dishes")
def top_wasted_dishes(
    days: int = Query(default=30, ge=7, le=365),
    limit: int = Query(default=10, ge=3, le=25),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    meals = (
        db.query(MealInstance)
        .options(
            joinedload(MealInstance.actual).joinedload(MealActual.dish_actuals),
            joinedload(MealInstance.dishes).joinedload(MealDish.dish),
        )
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .all()
    )

    # Prefer exact DishActual weighings if present; otherwise attribute meal waste proportionally to dishes served
    dish_stats: dict[str, dict] = defaultdict(lambda: {"total_waste_kg": 0.0, "occurrences": 0, "estimated": False})
    for m in meals:
        if not m.actual:
            continue
        if m.actual.dish_actuals:
            dish_lookup = {md.dish_id: md.dish.name for md in m.dishes if md.dish}
            for da in m.actual.dish_actuals:
                if da.unit == "kg":
                    name = dish_lookup.get(da.dish_id, f"Dish #{da.dish_id}")
                    dish_stats[name]["total_waste_kg"] += da.quantity_unserved + (da.quantity_plate_waste or 0.0)
                    dish_stats[name]["occurrences"] += 1
        elif m.dishes:
            total_meal_waste = m.actual.unserved_leftover_kg + m.actual.plate_waste_kg
            per_dish = total_meal_waste / max(1, len(m.dishes))
            for md in m.dishes:
                if md.dish:
                    # Slight weight down for popular dishes to reflect reality
                    factor = 0.78 if md.dish.is_popular_flag else 1.12
                    dish_stats[md.dish.name]["total_waste_kg"] += per_dish * factor
                    dish_stats[md.dish.name]["occurrences"] += 1
                    dish_stats[md.dish.name]["estimated"] = True

    ranked = sorted(dish_stats.items(), key=lambda kv: kv[1]["total_waste_kg"], reverse=True)[:limit]
    return [
        {
            "dish_name": name,
            "total_waste_kg": round(stats["total_waste_kg"], 1),
            "avg_waste_per_serving_kg": round(stats["total_waste_kg"] / max(1, stats["occurrences"]), 2),
            "occurrences": stats["occurrences"],
            "is_estimated_allocation": stats["estimated"],
        }
        for name, stats in ranked
    ]


@router.get("/forecast-accuracy")
def forecast_accuracy(
    days: int = Query(default=28, ge=7, le=180),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    end_d = date.today() + timedelta(days=7)
    start_d = date.today() - timedelta(days=days)

    meals = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.actual))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .order_by(MealInstance.service_date.asc())
        .all()
    )
    if not meals:
        return []

    meal_ids = [m.id for m in meals]
    all_forecasts = (
        db.query(Forecast)
        .filter(Forecast.meal_instance_id.in_(meal_ids))
        .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
        .all()
    )
    f_map: dict[int, Forecast] = {}
    for f in all_forecasts:
        f_map.setdefault(f.meal_instance_id, f)

    # Lookup actual headcount for baseline same-meal-last-week comparison
    prev_actuals = (
        db.query(MealInstance.service_date, MealInstance.meal_type, MealActual.actual_headcount)
        .join(MealActual, MealActual.meal_instance_id == MealInstance.id)
        .filter(MealInstance.service_date >= start_d - timedelta(days=14))
        .all()
    )
    actual_lookup = {(d, mt): hc for d, mt, hc in prev_actuals}

    series = []
    for m in meals:
        f = f_map.get(m.id)
        base_hc = actual_lookup.get((m.service_date - timedelta(days=7), m.meal_type))
        if f is None and m.actual is None:
            continue
        series.append(
            {
                "label": f"{m.service_date.strftime('%b %d')} {m.meal_type[0].upper()}",
                "service_date": m.service_date.isoformat(),
                "meal_type": m.meal_type,
                "actual": m.actual.actual_headcount if m.actual else None,
                "predicted": round(f.predicted_headcount, 1) if f else None,
                "planned": f.planned_headcount if f else None,
                "range_low": round(f.range_low, 1) if f else None,
                "range_high": round(f.range_high, 1) if f else None,
                "baseline_last_week": base_hc,
            }
        )
    return series


@router.get("/alerts")
def anomaly_alerts(
    days: int = Query(default=30, ge=7, le=180),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """FR10: Detect unusually high waste, high forecast errors, and shortage events."""
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    actuals = (
        db.query(MealActual)
        .join(MealInstance, MealActual.meal_instance_id == MealInstance.id)
        .options(joinedload(MealActual.meal_instance))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .order_by(MealInstance.service_date.desc())
        .all()
    )
    if not actuals:
        return {"alerts": [], "summary": {"high_waste": 0, "high_error": 0, "shortage": 0}}

    meal_ids = [a.meal_instance_id for a in actuals]
    forecasts = (
        db.query(Forecast)
        .filter(Forecast.meal_instance_id.in_(meal_ids))
        .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
        .all()
    )
    f_map: dict[int, Forecast] = {}
    for f in forecasts:
        f_map.setdefault(f.meal_instance_id, f)

    waste_vals = np.array([a.unserved_leftover_kg + a.plate_waste_kg for a in actuals], dtype=float)
    waste_mean = float(np.mean(waste_vals))
    waste_std = float(np.std(waste_vals))
    waste_threshold = max(25.0, waste_mean + 1.5 * waste_std)

    errors = [
        abs(a.actual_headcount - f_map[a.meal_instance_id].predicted_headcount)
        for a in actuals
        if a.meal_instance_id in f_map
    ]
    error_threshold = max(30.0, float(np.mean(errors)) * 1.8) if errors else 35.0

    alerts: list[dict] = []
    counts = {"high_waste": 0, "high_error": 0, "shortage": 0}
    for a in actuals:
        m = a.meal_instance
        total_w = a.unserved_leftover_kg + a.plate_waste_kg
        if total_w > waste_threshold:
            counts["high_waste"] += 1
            alerts.append(
                {
                    "type": "high_waste",
                    "severity": "warning",
                    "service_date": m.service_date.isoformat(),
                    "meal_type": m.meal_type,
                    "metric": round(total_w, 1),
                    "threshold": round(waste_threshold, 1),
                    "message": f"Total waste {total_w:.1f} kg exceeded threshold ({waste_threshold:.1f} kg) — unserved {a.unserved_leftover_kg:.1f} kg, plate {a.plate_waste_kg:.1f} kg.",
                }
            )
        f = f_map.get(a.meal_instance_id)
        if f is not None:
            err = abs(a.actual_headcount - f.predicted_headcount)
            if err > error_threshold:
                counts["high_error"] += 1
                alerts.append(
                    {
                        "type": "high_error",
                        "severity": "info",
                        "service_date": m.service_date.isoformat(),
                        "meal_type": m.meal_type,
                        "metric": round(err, 1),
                        "threshold": round(error_threshold, 1),
                        "message": f"Forecast error of {err:.0f} diners (actual {a.actual_headcount} vs predicted {f.predicted_headcount:.0f}).",
                    }
                )
        if a.ran_short:
            counts["shortage"] += 1
            alerts.append(
                {
                    "type": "shortage",
                    "severity": "critical",
                    "service_date": m.service_date.isoformat(),
                    "meal_type": m.meal_type,
                    "metric": a.actual_headcount,
                    "threshold": None,
                    "message": f"Food ran short during service ({a.actual_headcount} diners, {a.total_prepared_kg:.1f} kg prepared).",
                }
            )

    alerts.sort(key=lambda x: x["service_date"], reverse=True)
    return {"alerts": alerts[:25], "summary": counts, "total_alerts": len(alerts)}


@router.get("/export/csv")
def export_report_csv(
    days: int = Query(default=30, ge=7, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    """FR11: Export logged meals, forecasts, and waste metrics as a downloadable CSV report."""
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    actuals = (
        db.query(MealActual)
        .join(MealInstance, MealActual.meal_instance_id == MealInstance.id)
        .options(joinedload(MealActual.meal_instance))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .order_by(MealInstance.service_date.asc())
        .all()
    )
    meal_ids = [a.meal_instance_id for a in actuals]
    f_map: dict[int, Forecast] = {}
    if meal_ids:
        for f in (
            db.query(Forecast)
            .filter(Forecast.meal_instance_id.in_(meal_ids))
            .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
            .all()
        ):
            f_map.setdefault(f.meal_instance_id, f)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "service_date",
            "meal_type",
            "actual_headcount",
            "predicted_headcount",
            "planned_headcount",
            "total_prepared_kg",
            "unserved_leftover_kg",
            "plate_waste_kg",
            "total_waste_kg",
            "waste_per_diner_g",
            "ran_short",
            "is_unusual_day",
            "notes",
            "is_synthetic",
        ]
    )
    for a in actuals:
        m = a.meal_instance
        f = f_map.get(a.meal_instance_id)
        total_w = a.unserved_leftover_kg + a.plate_waste_kg
        w_per_diner = round(total_w / a.actual_headcount * 1000.0, 1) if a.actual_headcount > 0 else 0.0
        writer.writerow(
            [
                m.service_date.isoformat(),
                m.meal_type,
                a.actual_headcount,
                round(f.predicted_headcount, 1) if f else "",
                f.planned_headcount if f else "",
                round(a.total_prepared_kg, 2),
                round(a.unserved_leftover_kg, 2),
                round(a.plate_waste_kg, 2),
                round(total_w, 2),
                w_per_diner,
                int(a.ran_short),
                int(m.is_unusual_day),
                a.notes or "",
                int(a.is_synthetic),
            ]
        )

    buf.seek(0)
    filename = f"messpulse_report_{days}d.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
