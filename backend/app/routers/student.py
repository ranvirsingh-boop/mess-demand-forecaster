from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import MealDish, MealInstance, MealRating, StudentOptOut, User
from ..schemas import OptOutUpdate, RatingUpdate, StudentMealOut
from ..security import require_roles
from ..services.cooking_sheet import MEAL_TYPES

router = APIRouter(prefix="/api", tags=["Student Portal"])


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.get("/student/meals", response_model=list[StudentMealOut])
def list_student_meals(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
):
    start_d = date.today() - timedelta(days=2)
    end_d = date.today() + timedelta(days=6)
    now = datetime.now(timezone.utc)

    meals = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.dishes).joinedload(MealDish.dish))
        .filter(MealInstance.service_date >= start_d, MealInstance.service_date <= end_d)
        .all()
    )
    order = {mt: i for i, mt in enumerate(MEAL_TYPES)}
    meals.sort(key=lambda m: (m.service_date, order.get(m.meal_type, 99)))
    meal_ids = [m.id for m in meals]

    my_opts = {
        o.meal_instance_id: o.is_skipped
        for o in db.query(StudentOptOut)
        .filter(StudentOptOut.student_user_id == current_user.id, StudentOptOut.meal_instance_id.in_(meal_ids))
        .all()
    } if meal_ids else {}

    my_ratings = {
        r.meal_instance_id: (r.rating, r.comment)
        for r in db.query(MealRating)
        .filter(MealRating.student_user_id == current_user.id, MealRating.meal_instance_id.in_(meal_ids))
        .all()
    } if meal_ids else {}

    avg_ratings = {
        mid: round(float(avg_r), 2)
        for mid, avg_r in db.query(MealRating.meal_instance_id, func.avg(MealRating.rating))
        .filter(MealRating.meal_instance_id.in_(meal_ids))
        .group_by(MealRating.meal_instance_id)
        .all()
    } if meal_ids else {}

    out: list[StudentMealOut] = []
    for m in meals:
        cutoff = _ensure_utc(m.opt_out_cutoff_at)
        start = _ensure_utc(m.scheduled_start_at)
        can_opt_out = now < cutoff and m.status == "planned"
        can_rate = now >= start or m.status == "completed"
        my_r, my_c = my_ratings.get(m.id, (None, None))
        out.append(
            StudentMealOut(
                id=m.id,
                service_date=m.service_date,
                meal_type=m.meal_type,
                scheduled_start_at=start,
                opt_out_cutoff_at=cutoff,
                can_opt_out=can_opt_out,
                is_skipped=my_opts.get(m.id, False),
                dishes=[md.dish.name for md in m.dishes if md.dish],
                status=m.status,
                can_rate=can_rate,
                my_rating=my_r,
                my_comment=my_c,
                avg_rating=avg_ratings.get(m.id, m.synthetic_avg_rating),
            )
        )
    return out


@router.put("/opt-outs/{meal_id}")
def toggle_opt_out(
    meal_id: int,
    payload: OptOutUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
):
    meal = db.get(MealInstance, meal_id)
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    cutoff = _ensure_utc(meal.opt_out_cutoff_at)
    if datetime.now(timezone.utc) >= cutoff or meal.status != "planned":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Opt-out cut-off time has already passed for this meal",
        )

    existing = (
        db.query(StudentOptOut)
        .filter(StudentOptOut.meal_instance_id == meal.id, StudentOptOut.student_user_id == current_user.id)
        .first()
    )
    if existing:
        existing.is_skipped = payload.is_skipped
    else:
        db.add(
            StudentOptOut(
                meal_instance_id=meal.id,
                student_user_id=current_user.id,
                is_skipped=payload.is_skipped,
            )
        )
    db.commit()
    return {"ok": True, "meal_instance_id": meal.id, "is_skipped": payload.is_skipped}


@router.put("/ratings/{meal_id}")
def rate_meal(
    meal_id: int,
    payload: RatingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("student")),
):
    meal = db.get(MealInstance, meal_id)
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    start = _ensure_utc(meal.scheduled_start_at)
    if datetime.now(timezone.utc) < start and meal.status != "completed":
        raise HTTPException(status_code=409, detail="You can only rate a meal after it starts")

    existing = (
        db.query(MealRating)
        .filter(MealRating.meal_instance_id == meal.id, MealRating.student_user_id == current_user.id)
        .first()
    )
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment.strip() if payload.comment else None
    else:
        db.add(
            MealRating(
                meal_instance_id=meal.id,
                student_user_id=current_user.id,
                rating=payload.rating,
                comment=payload.comment.strip() if payload.comment else None,
            )
        )
    db.commit()
    return {"ok": True, "meal_instance_id": meal.id, "rating": payload.rating}
