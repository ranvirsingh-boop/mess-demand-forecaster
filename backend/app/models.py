from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # admin | manager | kitchen | student
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)  # grain | dal | sabzi | roti | snack | beverage | sweet | side
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="kg")  # kg | L | pcs
    is_raw_basis: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_portion_per_person: Mapped[float] = mapped_column(Float, nullable=False)
    default_uptake_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.85)
    is_popular_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_special_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class WeeklyMenuTemplate(Base):
    __tablename__ = "weekly_menu_templates"
    __table_args__ = (
        UniqueConstraint("day_of_week", "meal_type", "dish_id", name="uq_template_day_meal_dish"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False, index=True)  # 0=Mon..6=Sun
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    portion_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    uptake_override: Mapped[float | None] = mapped_column(Float, nullable=True)

    dish: Mapped[Dish] = relationship("Dish")


class MealInstance(Base):
    __tablename__ = "meal_instances"
    __table_args__ = (
        UniqueConstraint("service_date", "meal_type", name="uq_meal_date_type"),
        Index("ix_meal_date_type", "service_date", "meal_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    scheduled_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opt_out_cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")  # planned | completed | cancelled
    is_unusual_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unusual_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    synthetic_opt_out_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    synthetic_avg_rating: Mapped[float | None] = mapped_column(Float, nullable=True)

    dishes: Mapped[list[MealDish]] = relationship(
        "MealDish", back_populates="meal_instance", cascade="all, delete-orphan"
    )
    actual: Mapped[MealActual | None] = relationship(
        "MealActual", back_populates="meal_instance", uselist=False, cascade="all, delete-orphan"
    )
    forecasts: Mapped[list[Forecast]] = relationship(
        "Forecast", back_populates="meal_instance", cascade="all, delete-orphan"
    )
    overrides: Mapped[list[ManagerOverride]] = relationship(
        "ManagerOverride", back_populates="meal_instance", cascade="all, delete-orphan"
    )


class MealDish(Base):
    __tablename__ = "meal_dishes"
    __table_args__ = (UniqueConstraint("meal_instance_id", "dish_id", name="uq_meal_dish"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(ForeignKey("meal_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    portion_per_person: Mapped[float] = mapped_column(Float, nullable=False)
    uptake_share: Mapped[float] = mapped_column(Float, nullable=False)

    meal_instance: Mapped[MealInstance] = relationship("MealInstance", back_populates="dishes")
    dish: Mapped[Dish] = relationship("Dish")


class MealActual(Base):
    __tablename__ = "meal_actuals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(
        ForeignKey("meal_instances.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    actual_headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    total_prepared_kg: Mapped[float] = mapped_column(Float, nullable=False)
    unserved_leftover_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    plate_waste_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ran_short: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    logged_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    meal_instance: Mapped[MealInstance] = relationship("MealInstance", back_populates="actual")
    dish_actuals: Mapped[list[DishActual]] = relationship(
        "DishActual", back_populates="meal_actual", cascade="all, delete-orphan"
    )


class DishActual(Base):
    __tablename__ = "dish_actuals"
    __table_args__ = (UniqueConstraint("meal_actual_id", "dish_id", name="uq_dish_actual"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_actual_id: Mapped[int] = mapped_column(ForeignKey("meal_actuals.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity_prepared: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_unserved: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quantity_plate_waste: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="kg")

    meal_actual: Mapped[MealActual] = relationship("MealActual", back_populates="dish_actuals")
    dish: Mapped[Dish] = relationship("Dish")


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)  # holiday | exam | festival | campus_event | break
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    expected_impact: Mapped[float | None] = mapped_column(Float, nullable=True)


class WeatherDaily(Base):
    __tablename__ = "weather_daily"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    weather_date: Mapped[date] = mapped_column(Date, unique=True, index=True, nullable=False)
    temp_max_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_min_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_mean_c: Mapped[float] = mapped_column(Float, nullable=False)
    rainfall_mm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="open_meteo")  # open_meteo | manual | synthetic | csv
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentOptOut(Base):
    __tablename__ = "student_opt_outs"
    __table_args__ = (UniqueConstraint("meal_instance_id", "student_user_id", name="uq_opt_out_meal_student"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(ForeignKey("meal_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    student_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    is_skipped: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class MealRating(Base):
    __tablename__ = "meal_ratings"
    __table_args__ = (UniqueConstraint("meal_instance_id", "student_user_id", name="uq_rating_meal_student"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(ForeignKey("meal_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    student_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..5
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelRun(Base):
    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    train_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    train_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    test_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    test_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mape: Mapped[float] = mapped_column(Float, nullable=False)
    shortage_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    buffer_p85_error: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    artifact_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    feature_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (Index("ix_forecast_meal_gen", "meal_instance_id", "generated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(ForeignKey("meal_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    model_run_id: Mapped[int | None] = mapped_column(ForeignKey("model_runs.id", ondelete="SET NULL"), nullable=True)
    prediction_source: Mapped[str] = mapped_column(String(24), nullable=False, default="model")  # model | fallback_avg
    predicted_headcount: Mapped[float] = mapped_column(Float, nullable=False)
    range_low: Mapped[float] = mapped_column(Float, nullable=False)
    range_high: Mapped[float] = mapped_column(Float, nullable=False)
    safety_buffer_headcount: Mapped[float] = mapped_column(Float, nullable=False)
    planned_headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    opt_out_count_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    meal_instance: Mapped[MealInstance] = relationship("MealInstance", back_populates="forecasts")
    model_run: Mapped[ModelRun | None] = relationship("ModelRun")


class ManagerOverride(Base):
    __tablename__ = "manager_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_instance_id: Mapped[int] = mapped_column(ForeignKey("meal_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    manager_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    original_planned_headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    override_headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(400), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    meal_instance: Mapped[MealInstance] = relationship("MealInstance", back_populates="overrides")
    manager: Mapped[User | None] = relationship("User")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
