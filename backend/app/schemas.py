from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["admin", "manager", "kitchen", "student"]
MealType = Literal["breakfast", "lunch", "snacks", "dinner"]
DishCategory = Literal["grain", "dal", "sabzi", "roti", "snack", "beverage", "sweet", "side"]
UnitType = Literal["kg", "L", "pcs"]
CalendarEventType = Literal["holiday", "exam", "festival", "campus_event", "break"]


# --- Auth & Users ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    role: RoleType
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: RoleType


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: RoleType | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


# --- Dishes ---
class DishBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: DishCategory
    unit: UnitType = "kg"
    is_raw_basis: bool = True
    default_portion_per_person: float = Field(gt=0)
    default_uptake_share: float = Field(gt=0, le=1.0)
    is_popular_flag: bool = False
    is_special_flag: bool = False
    is_active: bool = True


class DishCreate(DishBase):
    pass


class DishUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: DishCategory | None = None
    unit: UnitType | None = None
    is_raw_basis: bool | None = None
    default_portion_per_person: float | None = Field(default=None, gt=0)
    default_uptake_share: float | None = Field(default=None, gt=0, le=1.0)
    is_popular_flag: bool | None = None
    is_special_flag: bool | None = None
    is_active: bool | None = None


class DishOut(DishBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --- Menus & Meals ---
class TemplateDishInput(BaseModel):
    dish_id: int
    portion_override: float | None = Field(default=None, gt=0)
    uptake_override: float | None = Field(default=None, gt=0, le=1.0)


class TemplateUpdateRequest(BaseModel):
    dishes: list[TemplateDishInput]


class TemplateSlotOut(BaseModel):
    day_of_week: int
    meal_type: MealType
    dishes: list[dict]


class MealDishOut(BaseModel):
    id: int
    dish_id: int
    dish_name: str
    category: str
    unit: str
    is_raw_basis: bool
    portion_per_person: float
    uptake_share: float
    is_popular_flag: bool
    is_special_flag: bool


class MealDishUpdateItem(BaseModel):
    dish_id: int
    portion_per_person: float | None = Field(default=None, gt=0)
    uptake_share: float | None = Field(default=None, gt=0, le=1.0)


class MealDishesUpdateRequest(BaseModel):
    dishes: list[MealDishUpdateItem]


class GenerateMealsRequest(BaseModel):
    start_date: date
    days: int = Field(default=7, ge=1, le=60)


class MealActualSummary(BaseModel):
    id: int
    actual_headcount: int
    total_prepared_kg: float
    unserved_leftover_kg: float
    plate_waste_kg: float
    ran_short: bool
    notes: str | None
    is_synthetic: bool
    logged_at: datetime


class MealInstanceOut(BaseModel):
    id: int
    service_date: date
    meal_type: str
    scheduled_start_at: datetime
    opt_out_cutoff_at: datetime
    status: str
    is_unusual_day: bool
    unusual_reason: str | None
    is_synthetic: bool
    dishes: list[MealDishOut]
    opt_out_count: int = 0
    avg_rating: float | None = None
    actual: MealActualSummary | None = None


# --- Actuals ---
class DishActualInput(BaseModel):
    dish_id: int
    quantity_prepared: float = Field(ge=0)
    quantity_unserved: float = Field(default=0.0, ge=0)
    quantity_plate_waste: float | None = Field(default=None, ge=0)
    unit: UnitType = "kg"


class MealActualCreate(BaseModel):
    meal_instance_id: int
    actual_headcount: int = Field(ge=0, le=5000)
    total_prepared_kg: float = Field(ge=0)
    unserved_leftover_kg: float = Field(ge=0)
    plate_waste_kg: float = Field(ge=0)
    ran_short: bool = False
    is_unusual_day: bool = False
    unusual_reason: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=500)
    dish_actuals: list[DishActualInput] = []


class DishActualOut(BaseModel):
    id: int
    dish_id: int
    dish_name: str
    quantity_prepared: float
    quantity_unserved: float
    quantity_plate_waste: float | None
    unit: str


class MealActualOut(BaseModel):
    id: int
    meal_instance_id: int
    service_date: date
    meal_type: str
    actual_headcount: int
    total_prepared_kg: float
    unserved_leftover_kg: float
    plate_waste_kg: float
    ran_short: bool
    notes: str | None
    is_synthetic: bool
    logged_at: datetime
    dish_actuals: list[DishActualOut] = []


# --- Calendar & Weather & Settings ---
class CalendarEventCreate(BaseModel):
    event_date: date
    event_type: CalendarEventType
    name: str = Field(min_length=1, max_length=160)
    expected_impact: float | None = None


class CalendarEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_date: date
    event_type: str
    name: str
    expected_impact: float | None


class WeatherManualUpdate(BaseModel):
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    temp_mean_c: float
    rainfall_mm: float = Field(ge=0)


class WeatherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    weather_date: date
    temp_max_c: float | None
    temp_min_c: float | None
    temp_mean_c: float
    rainfall_mm: float
    source: str
    fetched_at: datetime


class SettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: str
    value: str
    description: str
    updated_at: datetime


class SettingsBulkUpdate(BaseModel):
    values: dict[str, str]


# --- Forecasts & Overrides ---
class OverrideRequest(BaseModel):
    override_headcount: int = Field(ge=0, le=5000)
    reason: str = Field(min_length=3, max_length=400)


class OverrideOut(BaseModel):
    id: int
    meal_instance_id: int
    original_planned_headcount: int
    override_headcount: int
    reason: str
    manager_name: str | None
    created_at: datetime


class ForecastOut(BaseModel):
    id: int
    meal_instance_id: int
    service_date: date
    meal_type: str
    prediction_source: str
    model_name: str | None
    predicted_headcount: float
    range_low: float
    range_high: float
    safety_buffer_headcount: float
    planned_headcount: int
    effective_planned_headcount: int
    opt_out_count_snapshot: int
    weather_temp_mean_c: float | None = None
    weather_rainfall_mm: float | None = None
    calendar_tags: list[str] = []
    override: OverrideOut | None = None
    generated_at: datetime
    actual_headcount: int | None = None


class CookingSheetItem(BaseModel):
    dish_id: int
    dish_name: str
    category: str
    unit: str
    is_raw_basis: bool
    portion_per_person: float
    uptake_share: float
    recommended_quantity: float


class CookingSheetOut(BaseModel):
    meal_instance_id: int
    service_date: date
    meal_type: str
    prediction_source: str
    predicted_headcount: float
    range_low: float
    range_high: float
    planned_headcount: int
    effective_planned_headcount: int
    override_reason: str | None = None
    opt_out_count: int = 0
    items: list[CookingSheetItem]


class ModelRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    model_name: str
    version_tag: str
    train_start_date: date
    train_end_date: date
    test_start_date: date
    test_end_date: date
    mae: float
    rmse: float
    mape: float
    shortage_rate: float
    buffer_p85_error: float
    is_active: bool
    feature_summary: dict | None
    trained_at: datetime


# --- Student ---
class OptOutUpdate(BaseModel):
    is_skipped: bool


class RatingUpdate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=500)


class StudentMealOut(BaseModel):
    id: int
    service_date: date
    meal_type: str
    scheduled_start_at: datetime
    opt_out_cutoff_at: datetime
    can_opt_out: bool
    is_skipped: bool
    dishes: list[str]
    status: str
    can_rate: bool
    my_rating: int | None = None
    my_comment: str | None = None
    avg_rating: float | None = None
