from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Configure isolated test DB before importing app
os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'data' / 'test_mess.db').as_posix()}"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["AUTO_SEED_DEMO_DATA"] = "true"

from app.config import get_settings

get_settings.cache_clear()

from app.database import SessionLocal, init_db
from app.main import app
from app.models import MealInstance
from app.seed import seed_all_if_empty


@pytest.fixture(scope="module")
def client():
    test_db = BACKEND_DIR / "data" / "test_mess.db"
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
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_campus(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "VIT Chennai" in r.json()["campus"]


def test_rbac_protection(client: TestClient):
    # Unauthenticated fails
    assert client.get("/api/forecasts").status_code == 401

    student_hdr = _login(client, "student@messpulse.in", "Student@123")
    kitchen_hdr = _login(client, "kitchen@messpulse.in", "Kitchen@123")
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")

    # Student cannot access manager/admin endpoints
    assert client.get("/api/forecasts", headers=student_hdr).status_code == 403
    assert client.get("/api/analytics/overview", headers=student_hdr).status_code == 403
    assert client.get("/api/users", headers=student_hdr).status_code == 403

    # Kitchen cannot access admin user CRUD or override forecasts
    assert client.get("/api/users", headers=kitchen_hdr).status_code == 403
    assert client.get("/api/forecasts", headers=kitchen_hdr).status_code == 200

    # Manager can view forecasts & analytics, but cannot manage user accounts
    assert client.get("/api/analytics/overview", headers=manager_hdr).status_code == 200
    assert client.get("/api/users", headers=manager_hdr).status_code == 403


def test_cooking_sheet_formula_and_override(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    fc_resp = client.get("/api/forecasts", headers=manager_hdr)
    assert fc_resp.status_code == 200
    forecasts = fc_resp.json()
    assert len(forecasts) > 0

    first = forecasts[0]
    meal_id = first["meal_instance_id"]

    # Override planned headcount with reason (FR7)
    ov_resp = client.post(
        f"/api/forecasts/{meal_id}/override",
        json={"override_headcount": 400, "reason": "Inter-hostel workshop guests arriving"},
        headers=manager_hdr,
    )
    assert ov_resp.status_code == 200, ov_resp.text
    assert ov_resp.json()["override_headcount"] == 400

    # Cooking sheet uses exact formula: effective_planned * uptake_share * portion_per_person (FR6)
    cs_resp = client.get(f"/api/forecasts/{meal_id}/cooking-sheet", headers=manager_hdr)
    assert cs_resp.status_code == 200
    sheet = cs_resp.json()
    assert sheet["effective_planned_headcount"] == 400
    assert len(sheet["items"]) > 0
    for item in sheet["items"]:
        expected = 400 * item["uptake_share"] * item["portion_per_person"]
        if item["unit"] == "pcs":
            assert item["recommended_quantity"] == float(round(expected))
        else:
            assert abs(item["recommended_quantity"] - round(expected, 2)) < 0.02


def test_student_opt_out_cutoff_and_rating(client: TestClient):
    student_hdr = _login(client, "student@messpulse.in", "Student@123")
    meals_resp = client.get("/api/student/meals", headers=student_hdr)
    assert meals_resp.status_code == 200
    meals = meals_resp.json()

    future_meal = next((m for m in meals if m["can_opt_out"]), None)
    assert future_meal is not None
    r1 = client.put(f"/api/opt-outs/{future_meal['id']}", json={"is_skipped": True}, headers=student_hdr)
    assert r1.status_code == 200
    assert r1.json()["is_skipped"] is True

    # Closed cut-off returns 409 Conflict
    closed_meal = next((m for m in meals if not m["can_opt_out"]), None)
    assert closed_meal is not None
    r2 = client.put(f"/api/opt-outs/{closed_meal['id']}", json={"is_skipped": True}, headers=student_hdr)
    assert r2.status_code == 409

    # Completed meal can be rated
    rateable = next((m for m in meals if m["can_rate"]), None)
    assert rateable is not None
    r3 = client.put(
        f"/api/ratings/{rateable['id']}",
        json={"rating": 4, "comment": "Good sambar today"},
        headers=student_hdr,
    )
    assert r3.status_code == 200


def test_csv_import_dry_run_and_commit(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    sample_csv = PROJECT_ROOT / "ml" / "data" / "mess_import_sample_14days.csv"
    assert sample_csv.exists()

    with sample_csv.open("rb") as f:
        r_dry = client.post(
            "/api/import/csv?dry_run=true",
            files={"file": ("sample.csv", f, "text/csv")},
            headers=manager_hdr,
        )
    assert r_dry.status_code == 200
    assert r_dry.json()["ok"] is True
    assert r_dry.json()["valid_rows"] == 56
    assert r_dry.json()["imported_rows"] == 0

    with sample_csv.open("rb") as f:
        r_commit = client.post(
            "/api/import/csv?dry_run=false",
            files={"file": ("sample.csv", f, "text/csv")},
            headers=manager_hdr,
        )
    assert r_commit.status_code == 200
    assert r_commit.json()["ok"] is True
    assert r_commit.json()["imported_rows"] + r_commit.json()["updated_rows"] == 56


def test_models_beat_baseline_and_synthetic_flag(client: TestClient):
    manager_hdr = _login(client, "manager@messpulse.in", "Manager@123")
    overview = client.get("/api/analytics/overview?days=60", headers=manager_hdr).json()
    assert overview["has_synthetic_data"] is True
    assert overview["active_model"] is not None
    assert overview["active_model"]["mae"] < overview["active_model"]["baseline_mae"]

    models_resp = client.get("/api/forecasts/models", headers=manager_hdr)
    assert models_resp.status_code == 200
    names = {m["model_name"] for m in models_resp.json()}
    assert {"baseline_last_week", "linear_regression", "random_forest", "xgboost"}.issubset(names)
