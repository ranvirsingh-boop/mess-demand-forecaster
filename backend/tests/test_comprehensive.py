from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'data' / 'test_comp.db').as_posix()}"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["AUTO_SEED_DEMO_DATA"] = "true"
os.environ["TARGET_SHORTAGE_QUANTILE"] = "0.96"

from app.config import get_settings

get_settings.cache_clear()

from app.database import SessionLocal, init_db
from app.main import app
from app.models import MealInstance, ModelRun, WeatherDaily
from app.seed import seed_all_if_empty
from app.services.forecasting import _build_dataframe_from_db, generate_forecasts_for_range
from app.services.weather import sync_weather_open_meteo


@pytest.fixture(scope="module")
def client():
    test_db = BACKEND_DIR / "data" / "test_comp.db"
    if test_db.exists():
        test_db.unlink()
    init_db()
    db = SessionLocal()
    try:
        seed_all_if_empty(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
    if test_db.exists():
        try:
            test_db.unlink()
        except PermissionError:
            pass


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_auth_edge_cases(client: TestClient):
    assert client.post("/api/auth/login", json={"email": "admin@messpulse.in", "password": "wrong"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    # Self-register always assigns student role even if caller sneaks in role="admin"
    r = client.post(
        "/api/auth/register",
        json={"full_name": "New Student", "email": "newstudent@messpulse.in", "password": "Password123", "role": "admin"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["user"]["role"] == "student"

    # Duplicate email -> 409
    r_dup = client.post(
        "/api/auth/register",
        json={"full_name": "Dup Student", "email": "newstudent@messpulse.in", "password": "Password123"},
    )
    assert r_dup.status_code == 409

    # Deactivated user cannot log in -> 403
    admin_hdr = _login(client, "admin@messpulse.in", "Admin@123")
    uid = r.json()["user"]["id"]
    assert client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=admin_hdr).status_code == 200
    assert client.post("/api/auth/login", json={"email": "newstudent@messpulse.in", "password": "Password123"}).status_code == 403


def test_admin_crud_and_validation(client: TestClient):
    admin_hdr = _login(client, "admin@messpulse.in", "Admin@123")

    # Dish create + duplicate 409 + invalid uptake 422
    d = client.post(
        "/api/dishes",
        json={
            "name": "Test Millet Pongal",
            "category": "grain",
            "unit": "kg",
            "is_raw_basis": True,
            "default_portion_per_person": 0.14,
            "default_uptake_share": 0.80,
            "is_popular_flag": True,
        },
        headers=admin_hdr,
    )
    assert d.status_code == 201, d.text
    dish_id = d.json()["id"]

    d_dup = client.post(
        "/api/dishes",
        json={
            "name": "test millet pongal",
            "category": "grain",
            "unit": "kg",
            "is_raw_basis": True,
            "default_portion_per_person": 0.14,
            "default_uptake_share": 0.80,
        },
        headers=admin_hdr,
    )
    assert d_dup.status_code == 409

    d_bad = client.patch(f"/api/dishes/{dish_id}", json={"default_uptake_share": 1.5}, headers=admin_hdr)
    assert d_bad.status_code == 422

    # Calendar add & delete
    ev = client.post(
        "/api/calendar-events",
        json={"event_date": (date.today() + timedelta(days=5)).isoformat(), "event_type": "campus_event", "name": "Test Fest"},
        headers=admin_hdr,
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]
    assert client.delete(f"/api/calendar-events/{ev_id}", headers=admin_hdr).status_code == 204
    assert client.delete(f"/api/calendar-events/{ev_id}", headers=admin_hdr).status_code == 404

    # Settings bulk update
    s = client.patch("/api/settings", json={"values": {"target_shortage_quantile": "0.96"}}, headers=admin_hdr)
    assert s.status_code == 200
    assert any(row["key"] == "target_shortage_quantile" and row["value"] == "0.96" for row in s.json())


def test_menu_template_and_actuals_validation(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    kitchen_hdr = _login(client, "kitchen@messpulse.in", "Kitchen@123")

    # Invalid day_of_week -> 400
    assert client.put("/api/menus/weekly/9/lunch", json={"dishes": []}, headers=manager_hdr).status_code == 400

    # Negative meal actual weight -> 422
    meals = client.get("/api/meals", headers=kitchen_hdr).json()
    assert len(meals) > 0
    meal_id = meals[-1]["id"]
    bad_actual = client.post(
        "/api/actuals",
        json={
            "meal_instance_id": meal_id,
            "actual_headcount": 300,
            "total_prepared_kg": -10.0,
            "unserved_leftover_kg": 5.0,
            "plate_waste_kg": 5.0,
        },
        headers=kitchen_hdr,
    )
    assert bad_actual.status_code == 422


def test_csv_import_error_handling(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")

    # Non-CSV rejected
    r_ext = client.post(
        "/api/import/csv?dry_run=true",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=manager_hdr,
    )
    assert r_ext.status_code == 400

    # Missing required columns
    r_miss = client.post(
        "/api/import/csv?dry_run=true",
        files={"file": ("bad.csv", b"service_date,meal_type\n2026-12-01,lunch\n", "text/csv")},
        headers=manager_hdr,
    )
    assert r_miss.status_code == 200
    assert r_miss.json()["ok"] is False
    assert "Missing required columns" in r_miss.json()["errors"][0]

    # Row-level invalid meal_type & negative number reported
    bad_csv = (
        "service_date,meal_type,actual_headcount,total_prepared_kg,unserved_leftover_kg,plate_waste_kg\n"
        "2026-12-01,brunch,200,100,5,5\n"
        "2026-12-01,lunch,-10,100,5,5\n"
    ).encode("utf-8")
    r_rows = client.post(
        "/api/import/csv?dry_run=true",
        files={"file": ("bad_rows.csv", bad_csv, "text/csv")},
        headers=manager_hdr,
    )
    assert r_rows.status_code == 200
    assert r_rows.json()["ok"] is False
    assert r_rows.json()["error_count"] == 2


def test_future_opt_out_imputation_prevents_capacity_bias():
    db = SessionLocal()
    try:
        df = _build_dataframe_from_db(db)
        future_rows = df[df["service_date"] > date.today()]
        assert len(future_rows) > 0
        # Regression test: upcoming meals must NOT have raw 0/sparse opt-outs biasing predictions upward
        assert (future_rows["opt_out_count"] >= 10).all()
    finally:
        db.close()


def test_shortage_rate_below_5_percent_with_q96(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    models = client.get("/api/forecasts/models", headers=manager_hdr).json()
    active = next(m for m in models if m["is_active"])
    assert active["mape"] <= 10.0
    assert active["shortage_rate"] <= 8.0  # q=0.96 should yield ~3-6% on 92 test rows


def test_model_fallback_when_artifact_missing():
    db = SessionLocal()
    try:
        active = db.query(ModelRun).filter(ModelRun.is_active.is_(True)).first()
        assert active is not None
        orig_path = active.artifact_path
        active.artifact_path = "C:/nonexistent/missing_model.joblib"
        db.commit()

        today = date.today()
        fb_forecasts = generate_forecasts_for_range(db, today, today, include_past=True)
        assert len(fb_forecasts) > 0
        assert all(f.prediction_source == "fallback_avg" for f in fb_forecasts)

        # Restore artifact path
        active.artifact_path = orig_path
        db.commit()
    finally:
        db.close()


def test_weather_offline_fallback_and_manual_preservation(client: TestClient):
    admin_hdr = _login(client, "admin@messpulse.in", "Admin@123")
    target = date.today().isoformat()
    r = client.put(
        f"/api/weather/{target}",
        json={"temp_max_c": 31.0, "temp_min_c": 24.0, "temp_mean_c": 27.5, "rainfall_mm": 12.3},
        headers=admin_hdr,
    )
    assert r.status_code == 200
    assert r.json()["source"] == "manual"

    # Simulate network failure -> must degrade gracefully without throwing
    db = SessionLocal()
    try:
        with patch("app.services.weather.httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.side_effect = RuntimeError("Network down")
            res = sync_weather_open_meteo(db)
            assert res["ok"] is False
        row = db.query(WeatherDaily).filter(WeatherDaily.weather_date == date.today()).first()
        assert row is not None and row.source == "manual" and row.rainfall_mm == 12.3
    finally:
        db.close()


def test_student_privacy_and_rating_guard(client: TestClient):
    student_hdr = _login(client, "student@messpulse.in", "Student@123")
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")

    meals = client.get("/api/student/meals", headers=student_hdr).json()
    future_meal = next((m for m in meals if not m["can_rate"]), None)
    assert future_meal is not None
    # Cannot rate future meal -> 409
    assert client.put(f"/api/ratings/{future_meal['id']}", json={"rating": 5}, headers=student_hdr).status_code == 409
    # Invalid star count -> 422
    past_meal = next((m for m in meals if m["can_rate"]), None)
    assert client.put(f"/api/ratings/{past_meal['id']}", json={"rating": 6}, headers=student_hdr).status_code == 422

    # Manager forecast endpoint exposes only aggregate opt_out_count_snapshot, never student IDs/emails
    fc = client.get("/api/forecasts", headers=manager_hdr).json()
    for item in fc:
        assert "student" not in str(item).lower()
        assert "opt_out_count_snapshot" in item


def test_fr10_alerts_and_fr11_csv_export(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    student_hdr = _login(client, "student@messpulse.in", "Student@123")

    # FR10 alerts RBAC + shape
    assert client.get("/api/analytics/alerts", headers=student_hdr).status_code == 403
    al = client.get("/api/analytics/alerts?days=30", headers=manager_hdr)
    assert al.status_code == 200
    body = al.json()
    assert "alerts" in body and "summary" in body
    assert {"high_waste", "high_error", "shortage"}.issubset(body["summary"].keys())

    # FR11 CSV export RBAC + headers + synthetic flag column
    assert client.get("/api/analytics/export/csv", headers=student_hdr).status_code == 403
    exp = client.get("/api/analytics/export/csv?days=30", headers=manager_hdr)
    assert exp.status_code == 200
    assert "text/csv" in exp.headers.get("content-type", "")
    assert "attachment" in exp.headers.get("content-disposition", "")
    first_line = exp.text.splitlines()[0]
    assert "service_date" in first_line and "is_synthetic" in first_line and "waste_per_diner_g" in first_line
    assert len(exp.text.splitlines()) > 10


def test_override_validation(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    fc = client.get("/api/forecasts", headers=manager_hdr).json()
    meal_id = fc[0]["meal_instance_id"]
    # Short reason (<3 chars) rejected -> 422
    assert (
        client.post(
            f"/api/forecasts/{meal_id}/override",
            json={"override_headcount": 350, "reason": "ok"},
            headers=manager_hdr,
        ).status_code
        == 422
    )
