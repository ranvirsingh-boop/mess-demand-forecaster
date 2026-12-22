from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AppSetting, CalendarEvent, Dish, User
from ..schemas import (
    CalendarEventCreate,
    CalendarEventOut,
    DishCreate,
    DishOut,
    DishUpdate,
    SettingOut,
    SettingsBulkUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
)
from ..security import hash_password, require_roles

router = APIRouter(prefix="/api", tags=["Admin"])


# --- Users ---
@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    return db.query(User).order_by(User.created_at.asc()).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already exists")
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password:
        user.password_hash = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    return user


# --- Dishes ---
@router.get("/dishes", response_model=list[DishOut])
def list_dishes(
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager", "kitchen")),
):
    q = db.query(Dish)
    if active_only:
        q = q.filter(Dish.is_active.is_(True))
    return q.order_by(Dish.category.asc(), Dish.name.asc()).all()


@router.post("/dishes", response_model=DishOut, status_code=status.HTTP_201_CREATED)
def create_dish(
    payload: DishCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    if db.query(Dish).filter(Dish.name.ilike(payload.name.strip())).first():
        raise HTTPException(status_code=409, detail="Dish with this name already exists")
    dish = Dish(**payload.model_dump())
    dish.name = dish.name.strip()
    db.add(dish)
    db.commit()
    db.refresh(dish)
    return dish


@router.patch("/dishes/{dish_id}", response_model=DishOut)
def update_dish(
    dish_id: int,
    payload: DishUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    dish = db.get(Dish, dish_id)
    if not dish:
        raise HTTPException(status_code=404, detail="Dish not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(dish, field, value.strip() if isinstance(value, str) and field == "name" else value)
    db.commit()
    db.refresh(dish)
    return dish


# --- Calendar events ---
@router.get("/calendar-events", response_model=list[CalendarEventOut])
def list_calendar_events(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    q = db.query(CalendarEvent)
    if start_date:
        q = q.filter(CalendarEvent.event_date >= start_date)
    if end_date:
        q = q.filter(CalendarEvent.event_date <= end_date)
    return q.order_by(CalendarEvent.event_date.asc()).all()


@router.post("/calendar-events", response_model=CalendarEventOut, status_code=status.HTTP_201_CREATED)
def create_calendar_event(
    payload: CalendarEventCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    ev = CalendarEvent(**payload.model_dump())
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


@router.delete("/calendar-events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_calendar_event(
    event_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    ev = db.get(CalendarEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Calendar event not found")
    db.delete(ev)
    db.commit()
    return None


# --- App settings ---
@router.get("/settings", response_model=list[SettingOut])
def list_settings(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "manager")),
):
    return db.query(AppSetting).order_by(AppSetting.key.asc()).all()


@router.patch("/settings", response_model=list[SettingOut])
def update_settings(
    payload: SettingsBulkUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    for key, val in payload.values.items():
        row = db.get(AppSetting, key)
        if row:
            row.value = str(val).strip()
        else:
            db.add(AppSetting(key=key, value=str(val).strip(), description=""))
    db.commit()
    return db.query(AppSetting).order_by(AppSetting.key.asc()).all()
