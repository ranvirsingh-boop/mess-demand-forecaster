from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..config import get_settings
from ..models import (
    AppSetting,
    CalendarEvent,
    Forecast,
    MealActual,
    MealDish,
    MealInstance,
    ModelRun,
    StudentOptOut,
    WeatherDaily,
)
from .cooking_sheet import MEAL_TYPES

logger = logging.getLogger(__name__)

NUMERIC_FEATURES = [
    "day_of_week",
    "is_weekend",
    "day_of_month",
    "is_month_start_week",
    "dish_count",
    "has_popular_dish",
    "has_special_dish",
    "is_holiday",
    "is_exam",
    "is_festival",
    "is_campus_event",
    "is_day_before_holiday",
    "is_day_after_holiday",
    "temp_mean_c",
    "rainfall_mm",
    "is_rainy",
    "lag_7d_same_meal",
    "lag_14d_same_meal",
    "rolling_4w_same_weekday_meal",
    "rolling_7d_meal_mean",
    "lag_1d_same_meal",
    "opt_out_count",
]

CATEGORICAL_FEATURES = ["meal_type"]


def _get_float_setting(db: Session, key: str, default: float) -> float:
    row = db.get(AppSetting, key)
    if not row:
        return default
    try:
        return float(row.value)
    except ValueError:
        return default


def _build_dataframe_from_db(db: Session) -> pd.DataFrame:
    """Build a strictly leak-free chronological dataframe from database records."""
    meals = (
        db.query(MealInstance)
        .options(joinedload(MealInstance.dishes).joinedload(MealDish.dish), joinedload(MealInstance.actual))
        .order_by(MealInstance.service_date.asc(), MealInstance.meal_type.asc())
        .all()
    )
    if not meals:
        return pd.DataFrame()

    cal_events = db.query(CalendarEvent).all()
    cal_map: dict[date, set[str]] = {}
    for ev in cal_events:
        cal_map.setdefault(ev.event_date, set()).add(ev.event_type)

    weather_rows = db.query(WeatherDaily).all()
    weather_map = {w.weather_date: w for w in weather_rows}

    # Aggregate-only opt-out counts (privacy: no individual student rows enter ML pipeline)
    opt_out_rows = (
        db.query(StudentOptOut.meal_instance_id, func.count(StudentOptOut.id))
        .filter(StudentOptOut.is_skipped.is_(True))
        .group_by(StudentOptOut.meal_instance_id)
        .all()
    )
    opt_out_map = {mid: int(cnt) for mid, cnt in opt_out_rows}

    # Default mean temperature fallback if a date has no weather record yet
    known_temps = [w.temp_mean_c for w in weather_rows if w.temp_mean_c is not None]
    default_temp = float(np.mean(known_temps)) if known_temps else 28.5

    records = []
    for m in meals:
        d = m.service_date
        ev_types = cal_map.get(d, set())
        next_ev = cal_map.get(d + timedelta(days=1), set())
        prev_ev = cal_map.get(d - timedelta(days=1), set())
        w = weather_map.get(d)

        is_holiday = int("holiday" in ev_types or "break" in ev_types)
        real_opt_outs = opt_out_map.get(m.id, 0)
        opt_out_count = real_opt_outs if real_opt_outs > 0 else int(m.synthetic_opt_out_count or 0)

        dish_count = len(m.dishes)
        has_popular = int(any(md.dish.is_popular_flag for md in m.dishes if md.dish))
        has_special = int(any(md.dish.is_special_flag for md in m.dishes if md.dish))

        records.append(
            {
                "meal_instance_id": m.id,
                "service_date": d,
                "meal_type": m.meal_type,
                "day_of_week": d.weekday(),
                "is_weekend": int(d.weekday() >= 5),
                "day_of_month": d.day,
                "is_month_start_week": int(d.day <= 7),
                "dish_count": dish_count,
                "has_popular_dish": has_popular,
                "has_special_dish": has_special,
                "is_holiday": is_holiday,
                "is_exam": int("exam" in ev_types),
                "is_festival": int("festival" in ev_types),
                "is_campus_event": int("campus_event" in ev_types),
                "is_day_before_holiday": int("holiday" in next_ev and not is_holiday),
                "is_day_after_holiday": int("holiday" in prev_ev and not is_holiday),
                "temp_mean_c": float(w.temp_mean_c) if w else default_temp,
                "rainfall_mm": float(w.rainfall_mm) if w else 0.0,
                "is_rainy": int((w.rainfall_mm if w else 0.0) >= 2.0),
                "opt_out_count": opt_out_count,
                "is_unusual_day": int(m.is_unusual_day),
                "actual_headcount": float(m.actual.actual_headcount) if m.actual else np.nan,
            }
        )

    df = pd.DataFrame(records)
    meal_order = {mt: i for i, mt in enumerate(MEAL_TYPES)}
    df["_mt_order"] = df["meal_type"].map(meal_order)
    df = df.sort_values(["service_date", "_mt_order"]).reset_index(drop=True)

    # Strictly causal lagged features (computed only from past dates >= 1 day prior)
    df["lag_1d_same_meal"] = np.nan
    df["lag_7d_same_meal"] = np.nan
    df["lag_14d_same_meal"] = np.nan
    df["rolling_4w_same_weekday_meal"] = np.nan
    df["rolling_7d_meal_mean"] = np.nan

    # Lookup map keyed by (date, meal_type) -> actual_headcount (only historical actuals)
    actual_lookup: dict[tuple[date, str], float] = {}
    for _, row in df.iterrows():
        if pd.notna(row["actual_headcount"]):
            actual_lookup[(row["service_date"], row["meal_type"])] = float(row["actual_headcount"])

    for idx, row in df.iterrows():
        d = row["service_date"]
        mt = row["meal_type"]

        # Exact day lags
        l1 = actual_lookup.get((d - timedelta(days=1), mt))
        l7 = actual_lookup.get((d - timedelta(days=7), mt))
        l14 = actual_lookup.get((d - timedelta(days=14), mt))

        # Trailing 4 weeks same weekday + meal
        w4_vals = [
            actual_lookup[(d - timedelta(days=7 * k), mt)]
            for k in range(1, 5)
            if (d - timedelta(days=7 * k), mt) in actual_lookup
        ]
        # Trailing 7 days same meal (excluding today)
        d7_vals = [
            actual_lookup[(d - timedelta(days=k), mt)]
            for k in range(1, 8)
            if (d - timedelta(days=k), mt) in actual_lookup
        ]

        df.at[idx, "lag_1d_same_meal"] = l1 if l1 is not None else np.nan
        df.at[idx, "lag_7d_same_meal"] = l7 if l7 is not None else np.nan
        df.at[idx, "lag_14d_same_meal"] = l14 if l14 is not None else np.nan
        df.at[idx, "rolling_4w_same_weekday_meal"] = float(np.mean(w4_vals)) if w4_vals else np.nan
        df.at[idx, "rolling_7d_meal_mean"] = float(np.mean(d7_vals)) if d7_vals else np.nan

    # Fill missing lag values with historical per-meal mean (fallback safe for early rows & forecasts)
    global_by_meal = df.dropna(subset=["actual_headcount"]).groupby("meal_type")["actual_headcount"].mean().to_dict()
    global_mean = float(df["actual_headcount"].dropna().mean()) if df["actual_headcount"].notna().any() else 320.0

    for col in [
        "lag_1d_same_meal",
        "lag_7d_same_meal",
        "lag_14d_same_meal",
        "rolling_4w_same_weekday_meal",
        "rolling_7d_meal_mean",
    ]:
        df[col] = df[col].fillna(df["meal_type"].map(global_by_meal)).fillna(global_mean)

    # Impute historical median opt-out count for unlogged upcoming meals whenever opt-outs are empty
    # or still trivially sparse (< 15% of historical median), preventing the model from assuming
    # near-100% turnout before cut-off or during partial student adoption.
    hist_opt = df.dropna(subset=["actual_headcount"])
    if not hist_opt.empty and float(hist_opt["opt_out_count"].median()) >= 10:
        med_by_mt_dow = hist_opt.groupby(["meal_type", "day_of_week"])["opt_out_count"].median().to_dict()
        med_by_mt = hist_opt.groupby("meal_type")["opt_out_count"].median().to_dict()
        for idx, row in df.iterrows():
            if pd.isna(row["actual_headcount"]):
                mt = row["meal_type"]
                dow = int(row["day_of_week"])
                med = float(med_by_mt_dow.get((mt, dow), med_by_mt.get(mt, 0)))
                sparse_threshold = max(3, int(round(med * 0.15)))
                if int(row["opt_out_count"]) < sparse_threshold:
                    df.at[idx, "opt_out_count"] = int(round(med))

    df = df.drop(columns=["_mt_order"])
    return df


def _make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, buffer_val: float) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    denom = np.where(y_true == 0, 1.0, y_true)
    mape = float(np.mean(np.abs((y_true - y_pred) / denom)) * 100.0)
    planned = np.ceil(y_pred + buffer_val)
    shortage_rate = float(np.mean(y_true > planned) * 100.0)
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape": round(mape, 2),
        "shortage_rate": round(shortage_rate, 2),
    }


def train_and_compare_models(db: Session, test_ratio: float = 0.20) -> list[ModelRun]:
    """Chronologically train & compare baseline, Linear Regression, Random Forest & XGBoost.

    Promotes the lowest-MAE ML model as active while keeping previous runs for comparison.
    """
    settings = get_settings()
    df = _build_dataframe_from_db(db)
    hist = df.dropna(subset=["actual_headcount"]).copy().reset_index(drop=True)
    if len(hist) < 40:
        raise ValueError(f"Need at least 40 historical meals to train models (found {len(hist)}).")

    # Skip first 7 rows when lags are still cold if enough data exists
    if len(hist) > 80:
        hist = hist.iloc[28:].reset_index(drop=True)

    # Strictly chronological split by date (never random!)
    unique_dates = sorted(hist["service_date"].unique())
    split_idx = max(1, int(len(unique_dates) * (1.0 - test_ratio)))
    split_date = unique_dates[split_idx]
    train_df = hist[hist["service_date"] < split_date].copy()
    test_df = hist[hist["service_date"] >= split_date].copy()

    if len(train_df) < 20 or len(test_df) < 8:
        split_pos = int(len(hist) * 0.8)
        train_df = hist.iloc[:split_pos].copy()
        test_df = hist.iloc[split_pos:].copy()

    # Optional: exclude explicitly flagged unusual days from training loss (keep in test evaluation!)
    train_clean = train_df[train_df["is_unusual_day"] == 0]
    if len(train_clean) >= 20:
        train_df_fit = train_clean
    else:
        train_df_fit = train_df

    feature_cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    X_train = train_df_fit[feature_cols]
    y_train = train_df_fit["actual_headcount"].to_numpy()
    X_test = test_df[feature_cols]
    y_test = test_df["actual_headcount"].to_numpy()

    quantile = min(0.98, max(0.50, _get_float_setting(db, "target_shortage_quantile", settings.target_shortage_quantile)))
    models_dir = Path(settings.models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    version_tag = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")

    # 1. Baseline: same meal from the previous week (lag_7d_same_meal)
    baseline_pred = test_df["lag_7d_same_meal"].to_numpy()
    baseline_resid = y_test - baseline_pred
    baseline_buf = float(max(0.0, np.quantile(baseline_resid, quantile)))
    baseline_metrics = _compute_metrics(y_test, baseline_pred, baseline_buf)

    candidates: list[tuple[str, Pipeline]] = [
        (
            "linear_regression",
            Pipeline([("prep", _make_preprocessor()), ("model", Ridge(alpha=5.0))]),
        ),
        (
            "random_forest",
            Pipeline(
                [
                    ("prep", _make_preprocessor()),
                    (
                        "model",
                        RandomForestRegressor(
                            n_estimators=220,
                            max_depth=12,
                            min_samples_leaf=2,
                            random_state=42,
                            n_jobs=-1,
                        ),
                    ),
                ]
            ),
        ),
    ]

    try:
        from xgboost import XGBRegressor

        candidates.append(
            (
                "xgboost",
                Pipeline(
                    [
                        ("prep", _make_preprocessor()),
                        (
                            "model",
                            XGBRegressor(
                                n_estimators=260,
                                max_depth=4,
                                learning_rate=0.05,
                                subsample=0.85,
                                colsample_bytree=0.85,
                                random_state=42,
                                verbosity=0,
                            ),
                        ),
                    ]
                ),
            )
        )
    except Exception as exc:
        logger.warning("XGBoost unavailable, skipping candidate: %s", exc)

    # Mark previously active runs inactive (keep them in DB & disk for comparison/audit)
    db.query(ModelRun).filter(ModelRun.is_active.is_(True)).update({"is_active": False})

    runs: list[ModelRun] = []
    baseline_run = ModelRun(
        model_name="baseline_last_week",
        version_tag=version_tag,
        train_start_date=train_df["service_date"].min(),
        train_end_date=train_df["service_date"].max(),
        test_start_date=test_df["service_date"].min(),
        test_end_date=test_df["service_date"].max(),
        mae=baseline_metrics["mae"],
        rmse=baseline_metrics["rmse"],
        mape=baseline_metrics["mape"],
        shortage_rate=baseline_metrics["shortage_rate"],
        buffer_p85_error=round(baseline_buf, 2),
        is_active=False,
        artifact_path=None,
        feature_summary={
            "method": "lag_7d_same_meal",
            "train_rows": int(len(train_df_fit)),
            "test_rows": int(len(test_df)),
            "quantile": quantile,
            "q10": round(float(np.quantile(baseline_resid, 0.10)), 2),
            "q90": round(float(np.quantile(baseline_resid, 0.90)), 2),
        },
    )
    db.add(baseline_run)
    runs.append(baseline_run)

    best_run: ModelRun | None = None
    best_mae = float("inf")

    for name, pipe in candidates:
        pipe.fit(X_train, y_train)
        preds = np.clip(pipe.predict(X_test), 0.0, None)
        resid = y_test - preds
        buffer_val = float(max(0.0, np.quantile(resid, quantile)))
        q10 = float(np.quantile(resid, 0.10))
        q90 = float(np.quantile(resid, 0.90))
        metrics = _compute_metrics(y_test, preds, buffer_val)

        # Save per-meal residual quantiles so intervals adapt to meal scale
        per_meal_buffers: dict[str, dict[str, float]] = {}
        for mt in MEAL_TYPES:
            mask = (test_df["meal_type"] == mt).to_numpy()
            if mask.sum() >= 5:
                r_mt = resid[mask]
                per_meal_buffers[mt] = {
                    "buffer": round(float(max(0.0, np.quantile(r_mt, quantile))), 2),
                    "q10": round(float(np.quantile(r_mt, 0.10)), 2),
                    "q90": round(float(np.quantile(r_mt, 0.90)), 2),
                }

        artifact_path = models_dir / f"{name}_{version_tag}.joblib"
        bundle = {
            "pipeline": pipe,
            "feature_cols": feature_cols,
            "buffer_global": buffer_val,
            "q10_global": q10,
            "q90_global": q90,
            "per_meal_buffers": per_meal_buffers,
            "quantile": quantile,
            "version_tag": version_tag,
        }
        joblib.dump(bundle, artifact_path)

        mae_vs_base_pct = (
            round((baseline_metrics["mae"] - metrics["mae"]) / baseline_metrics["mae"] * 100.0, 2)
            if baseline_metrics["mae"] > 0
            else 0.0
        )

        run = ModelRun(
            model_name=name,
            version_tag=version_tag,
            train_start_date=train_df["service_date"].min(),
            train_end_date=train_df["service_date"].max(),
            test_start_date=test_df["service_date"].min(),
            test_end_date=test_df["service_date"].max(),
            mae=metrics["mae"],
            rmse=metrics["rmse"],
            mape=metrics["mape"],
            shortage_rate=metrics["shortage_rate"],
            buffer_p85_error=round(buffer_val, 2),
            is_active=False,
            artifact_path=str(artifact_path),
            feature_summary={
                "feature_count": len(feature_cols),
                "train_rows": int(len(train_df_fit)),
                "test_rows": int(len(test_df)),
                "quantile": quantile,
                "q10": round(q10, 2),
                "q90": round(q90, 2),
                "mae_improvement_vs_baseline_pct": mae_vs_base_pct,
                "per_meal_buffers": per_meal_buffers,
            },
        )
        db.add(run)
        runs.append(run)

        if metrics["mae"] < best_mae:
            best_mae = metrics["mae"]
            best_run = run

    if best_run is not None:
        best_run.is_active = True

    db.commit()
    for r in runs:
        db.refresh(r)
    return runs


def generate_forecasts_for_range(
    db: Session,
    start_date: date,
    end_date: date,
    include_past: bool = False,
) -> list[Forecast]:
    """Generate forecasts using the active model artifact, falling back to trailing comparable average on error."""
    df = _build_dataframe_from_db(db)
    if df.empty:
        return []

    target_df = df[(df["service_date"] >= start_date) & (df["service_date"] <= end_date)].copy()
    if not include_past:
        target_df = target_df[target_df["service_date"] >= date.today()].copy()
    if target_df.empty:
        return []

    active_run = (
        db.query(ModelRun)
        .filter(ModelRun.is_active.is_(True))
        .order_by(ModelRun.trained_at.desc())
        .first()
    )

    bundle = None
    if active_run and active_run.artifact_path and Path(active_run.artifact_path).exists():
        try:
            bundle = joblib.load(active_run.artifact_path)
        except Exception as exc:
            logger.error("Failed loading active model artifact (%s); using fallback average.", exc)
            bundle = None

    capacity = int(_get_float_setting(db, "mess_capacity", float(get_settings().mess_capacity)))
    created: list[Forecast] = []

    for _, row in target_df.iterrows():
        mt = row["meal_type"]
        opt_out_snap = int(row["opt_out_count"])
        meal_id = int(row["meal_instance_id"])

        prediction_source = "model"
        model_run_id = active_run.id if active_run else None
        try:
            if bundle is None:
                raise RuntimeError("No trained model artifact available")
            X_one = pd.DataFrame([row[bundle["feature_cols"]].to_dict()])
            pred = float(np.clip(bundle["pipeline"].predict(X_one)[0], 0.0, capacity))
            pm = bundle.get("per_meal_buffers", {}).get(mt)
            if pm:
                buf = float(pm["buffer"])
                q10 = float(pm["q10"])
                q90 = float(pm["q90"])
            else:
                buf = float(bundle["buffer_global"])
                q10 = float(bundle["q10_global"])
                q90 = float(bundle["q90_global"])
        except Exception as exc:
            logger.warning("Model prediction failed for meal %s (%s); using fallback_avg.", meal_id, exc)
            prediction_source = "fallback_avg"
            model_run_id = None
            pred = float(row["rolling_4w_same_weekday_meal"])
            buf = round(max(12.0, pred * 0.06), 1)
            q10 = -round(pred * 0.08, 1)
            q90 = round(pred * 0.08, 1)

        range_low = max(0.0, min(pred, pred + q10))
        range_high = min(float(capacity), max(pred, pred + q90))
        planned = int(min(capacity, math.ceil(pred + buf)))

        forecast = Forecast(
            meal_instance_id=meal_id,
            model_run_id=model_run_id,
            prediction_source=prediction_source,
            predicted_headcount=round(pred, 1),
            range_low=round(range_low, 1),
            range_high=round(range_high, 1),
            safety_buffer_headcount=round(buf, 1),
            planned_headcount=planned,
            opt_out_count_snapshot=opt_out_snap,
        )
        db.add(forecast)
        created.append(forecast)

    db.commit()
    for f in created:
        db.refresh(f)
    return created
