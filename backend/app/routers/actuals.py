from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import DishActual, MealActual, MealInstance, User
from ..schemas import DishActualOut, MealActualCreate, MealActualOut
from ..security import require_roles
from ..services.csv_import import process_csv_import

router = APIRouter(prefix="/api", tags=["Actuals & Import"])


def _to_actual_out(a: MealActual) -> MealActualOut:
    return MealActualOut(
        id=a.id,
        meal_instance_id=a.meal_instance_id,
        service_date=a.meal_instance.service_date,
        meal_type=a.meal_instance.meal_type,
        actual_headcount=a.actual_headcount,
        total_prepared_kg=a.total_prepared_kg,
        unserved_leftover_kg=a.unserved_leftover_kg,
        plate_waste_kg=a.plate_waste_kg,
        ran_short=a.ran_short,
        notes=a.notes,
        is_synthetic=a.is_synthetic,
        logged_at=a.logged_at,
        dish_actuals=[
            DishActualOut(
                id=da.id,
                dish_id=da.dish_id,
                dish_name=da.dish.name if da.dish else "",
                quantity_prepared=da.quantity_prepared,
                quantity_unserved=da.quantity_unserved,
                quantity_plate_waste=da.quantity_plate_waste,
                unit=da.unit,
            )
            for da in a.dish_actuals
        ],
    )


@router.get("/actuals", response_model=list[MealActualOut])
def list_actuals(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    if start_date is None:
        start_date = date.today() - timedelta(days=30)
    if end_date is None:
        end_date = date.today()

    rows = (
        db.query(MealActual)
        .join(MealInstance, MealActual.meal_instance_id == MealInstance.id)
        .options(
            joinedload(MealActual.meal_instance),
            joinedload(MealActual.dish_actuals).joinedload(DishActual.dish),
        )
        .filter(MealInstance.service_date >= start_date, MealInstance.service_date <= end_date)
        .order_by(MealInstance.service_date.desc())
        .all()
    )
    return [_to_actual_out(r) for r in rows]


@router.post("/actuals", response_model=MealActualOut)
def upsert_actual(
    payload: MealActualCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    meal = db.get(MealInstance, payload.meal_instance_id)
    if not meal:
        raise HTTPException(status_code=404, detail="Meal instance not found")

    now = datetime.now(timezone.utc)
    meal.status = "completed"
    meal.is_unusual_day = payload.is_unusual_day
    if payload.unusual_reason:
        meal.unusual_reason = payload.unusual_reason

    actual = db.query(MealActual).filter(MealActual.meal_instance_id == meal.id).first()
    if actual:
        actual.actual_headcount = payload.actual_headcount
        actual.total_prepared_kg = payload.total_prepared_kg
        actual.unserved_leftover_kg = payload.unserved_leftover_kg
        actual.plate_waste_kg = payload.plate_waste_kg
        actual.ran_short = payload.ran_short
        actual.notes = payload.notes
        actual.logged_by_user_id = current_user.id
        actual.is_synthetic = False
        actual.logged_at = now
        db.query(DishActual).filter(DishActual.meal_actual_id == actual.id).delete()
    else:
        actual = MealActual(
            meal_instance_id=meal.id,
            actual_headcount=payload.actual_headcount,
            total_prepared_kg=payload.total_prepared_kg,
            unserved_leftover_kg=payload.unserved_leftover_kg,
            plate_waste_kg=payload.plate_waste_kg,
            ran_short=payload.ran_short,
            notes=payload.notes,
            logged_by_user_id=current_user.id,
            is_synthetic=False,
            logged_at=now,
        )
        db.add(actual)
        db.flush()

    for da in payload.dish_actuals:
        db.add(
            DishActual(
                meal_actual_id=actual.id,
                dish_id=da.dish_id,
                quantity_prepared=da.quantity_prepared,
                quantity_unserved=da.quantity_unserved,
                quantity_plate_waste=da.quantity_plate_waste,
                unit=da.unit,
            )
        )

    db.commit()
    refreshed = (
        db.query(MealActual)
        .options(
            joinedload(MealActual.meal_instance),
            joinedload(MealActual.dish_actuals).joinedload(DishActual.dish),
        )
        .filter(MealActual.id == actual.id)
        .first()
    )
    return _to_actual_out(refreshed)


@router.post("/import/csv")
async def import_csv(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "manager")),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file")
    content = await file.read()
    return process_csv_import(db, content, user_id=current_user.id, dry_run=dry_run)
