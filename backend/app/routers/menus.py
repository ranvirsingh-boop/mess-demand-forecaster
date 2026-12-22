from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Dish, MealDish, MealInstance, MealRating, StudentOptOut, User, WeeklyMenuTemplate
from ..schemas import (
    GenerateMealsRequest,
    MealActualSummary,
    MealDishOut,
    MealDishesUpdateRequest,
    MealInstanceOut,
    MealType,
    TemplateUpdateRequest,
)
from ..security import get_current_user, require_roles
from ..services.cooking_sheet import MEAL_TYPES, ensure_meal_instance_from_template

router = APIRouter(prefix="/api", tags=["Menus & Meals"])


@router.get("/menus/weekly")
def get_weekly_menu(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rows = (
        db.query(WeeklyMenuTemplate)
        .options(joinedload(WeeklyMenuTemplate.dish))
        .order_by(WeeklyMenuTemplate.day_of_week.asc(), WeeklyMenuTemplate.meal_type.asc())
        .all()
    )
    grouped: dict[tuple[int, str], list[dict]] = {}
    for row in rows:
        key = (row.day_of_week, row.meal_type)
        grouped.setdefault(key, []).append(
            {
                "dish_id": row.dish_id,
                "dish_name": row.dish.name,
                "category": row.dish.category,
                "unit": row.dish.unit,
                "is_raw_basis": row.dish.is_raw_basis,
                "portion_per_person": row.portion_override if row.portion_override is not None else row.dish.default_portion_per_person,
                "uptake_share": row.uptake_override if row.uptake_override is not None else row.dish.default_uptake_share,
                "is_popular_flag": row.dish.is_popular_flag,
            }
        )

    out = []
    for dow in range(7):
        for mt in MEAL_TYPES:
            out.append({"day_of_week": dow, "meal_type": mt, "dishes": grouped.get((dow, mt), [])})
    return out


@router.put("/menus/weekly/{day_of_week}/{meal_type}")
def update_weekly_menu_slot(
    day_of_week: int,
    meal_type: MealType,
    payload: TemplateUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    if day_of_week < 0 or day_of_week > 6:
        raise HTTPException(status_code=400, detail="day_of_week must be 0..6")

    db.query(WeeklyMenuTemplate).filter(
        WeeklyMenuTemplate.day_of_week == day_of_week,
        WeeklyMenuTemplate.meal_type == meal_type,
    ).delete()

    seen: set[int] = set()
    for item in payload.dishes:
        if item.dish_id in seen:
            continue
        dish = db.get(Dish, item.dish_id)
        if not dish:
            raise HTTPException(status_code=404, detail=f"Dish {item.dish_id} not found")
        seen.add(item.dish_id)
        db.add(
            WeeklyMenuTemplate(
                day_of_week=day_of_week,
                meal_type=meal_type,
                dish_id=item.dish_id,
                portion_override=item.portion_override,
                uptake_override=item.uptake_override,
            )
        )
    db.commit()
    return {"ok": True, "day_of_week": day_of_week, "meal_type": meal_type, "dish_count": len(seen)}


@router.get("/meals", response_model=list[MealInstanceOut])
def list_meals(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    meal_type: MealType | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if start_date is None:
        start_date = date.today() - timedelta(days=3)
    if end_date is None:
        end_date = date.today() + timedelta(days=7)

    q = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.dishes).joinedload(MealDish.dish), joinedload(MealInstance.actual))
        .filter(MealInstance.service_date >= start_date, MealInstance.service_date <= end_date)
    )
    if meal_type:
        q = q.filter(MealInstance.meal_type == meal_type)

    meals = q.order_by(MealInstance.service_date.asc()).all()
    order = {mt: i for i, mt in enumerate(MEAL_TYPES)}
    meals.sort(key=lambda m: (m.service_date, order.get(m.meal_type, 99)))

    meal_ids = [m.id for m in meals]
    opt_counts: dict[int, int] = {}
    avg_ratings: dict[int, float] = {}
    if meal_ids:
        for mid, cnt in (
            db.query(StudentOptOut.meal_instance_id, func.count(StudentOptOut.id))
            .filter(StudentOptOut.meal_instance_id.in_(meal_ids), StudentOptOut.is_skipped.is_(True))
            .group_by(StudentOptOut.meal_instance_id)
            .all()
        ):
            opt_counts[mid] = int(cnt)
        for mid, avg_r in (
            db.query(MealRating.meal_instance_id, func.avg(MealRating.rating))
            .filter(MealRating.meal_instance_id.in_(meal_ids))
            .group_by(MealRating.meal_instance_id)
            .all()
        ):
            avg_ratings[mid] = round(float(avg_r), 2)

    result: list[MealInstanceOut] = []
    for m in meals:
        dishes_out = [
            MealDishOut(
                id=md.id,
                dish_id=md.dish_id,
                dish_name=md.dish.name,
                category=md.dish.category,
                unit=md.dish.unit,
                is_raw_basis=md.dish.is_raw_basis,
                portion_per_person=md.portion_per_person,
                uptake_share=md.uptake_share,
                is_popular_flag=md.dish.is_popular_flag,
                is_special_flag=md.dish.is_special_flag,
            )
            for md in m.dishes
            if md.dish
        ]
        real_opt = opt_counts.get(m.id, 0)
        opt_out_cnt = real_opt if real_opt > 0 else int(m.synthetic_opt_out_count or 0)
        rating = avg_ratings.get(m.id, m.synthetic_avg_rating)
        actual_summary = MealActualSummary.model_validate(m.actual, from_attributes=True) if m.actual else None

        result.append(
            MealInstanceOut(
                id=m.id,
                service_date=m.service_date,
                meal_type=m.meal_type,
                scheduled_start_at=m.scheduled_start_at,
                opt_out_cutoff_at=m.opt_out_cutoff_at,
                status=m.status,
                is_unusual_day=m.is_unusual_day,
                unusual_reason=m.unusual_reason,
                is_synthetic=m.is_synthetic,
                dishes=dishes_out,
                opt_out_count=opt_out_cnt,
                avg_rating=rating,
                actual=actual_summary,
            )
        )
    return result


@router.post("/meals/generate")
def generate_upcoming_meals(
    payload: GenerateMealsRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    created = 0
    for offset in range(payload.days):
        d = payload.start_date + timedelta(days=offset)
        for mt in MEAL_TYPES:
            existing = (
                db.query(MealInstance)
                .filter(MealInstance.service_date == d, MealInstance.meal_type == mt)
                .first()
            )
            if not existing:
                ensure_meal_instance_from_template(db, d, mt, is_synthetic=False)
                created += 1
    db.commit()
    return {"ok": True, "created_meals": created}


@router.put("/meals/{meal_id}/dishes")
def update_meal_dishes(
    meal_id: int,
    payload: MealDishesUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    meal = db.get(MealInstance, meal_id)
    if not meal:
        raise HTTPException(status_code=404, detail="Meal instance not found")

    db.query(MealDish).filter(MealDish.meal_instance_id == meal.id).delete()
    seen: set[int] = set()
    for item in payload.dishes:
        if item.dish_id in seen:
            continue
        dish = db.get(Dish, item.dish_id)
        if not dish:
            raise HTTPException(status_code=404, detail=f"Dish {item.dish_id} not found")
        seen.add(item.dish_id)
        db.add(
            MealDish(
                meal_instance_id=meal.id,
                dish_id=dish.id,
                portion_per_person=item.portion_per_person if item.portion_per_person is not None else dish.default_portion_per_person,
                uptake_share=item.uptake_share if item.uptake_share is not None else dish.default_uptake_share,
            )
        )
    db.commit()
    return {"ok": True, "meal_instance_id": meal.id, "dish_count": len(seen)}
