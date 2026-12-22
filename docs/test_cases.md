# Test Cases — College Mess Meal Demand Forecaster

| ID | Requirement | Scenario | Steps | Expected Result | Status |
|---|---|---|---|---|---|
| TC-01 | Health | API startup & campus config | `GET /api/health` | `200 OK`, `campus` contains `VIT Chennai` | Automated (`test_health_and_campus`) |
| TC-02 | FR1 | Unauthenticated request blocked | `GET /api/forecasts` without Bearer token | `401 Unauthorized` | Automated (`test_rbac_protection`) |
| TC-03 | FR1 | Student blocked from manager/admin APIs | Login as student → call `/api/forecasts`, `/api/analytics/overview`, `/api/users` | `403 Forbidden` on all three | Automated (`test_rbac_protection`) |
| TC-04 | FR1 | Kitchen staff scoped access | Login as kitchen → call `/api/forecasts` and `/api/users` | `200 OK` on forecasts (today only), `403 Forbidden` on `/api/users` | Automated (`test_rbac_protection`) |
| TC-05 | FR1 | Manager cannot manage user accounts | Login as manager → call `/api/users` | `403 Forbidden` | Automated (`test_rbac_protection`) |
| TC-06 | FR7 | Manager override planned headcount | `POST /api/forecasts/{meal_id}/override` with `400` and reason | `200 OK`, override stored and applied to cooking sheet | Automated (`test_cooking_sheet_formula_and_override`) |
| TC-07 | FR6 | Cooking sheet quantity formula | `GET /api/forecasts/{meal_id}/cooking-sheet` after override=`400` | Every dish matches `400 × uptake_share × portion_per_person` (rounded for `pcs`) | Automated (`test_cooking_sheet_formula_and_override`) |
| TC-08 | FR9 | Student opt-out before cut-off | `PUT /api/opt-outs/{future_meal_id}` with `is_skipped=true` | `200 OK`, saved | Automated (`test_student_opt_out_cutoff_and_rating`) |
| TC-09 | FR9 | Student opt-out after cut-off | `PUT /api/opt-outs/{closed_meal_id}` with `is_skipped=true` | `409 Conflict` | Automated (`test_student_opt_out_cutoff_and_rating`) |
| TC-10 | FR9 | Student meal rating after meal starts | `PUT /api/ratings/{completed_meal_id}` with `rating=4` | `200 OK`, saved | Automated (`test_student_opt_out_cutoff_and_rating`) |
| TC-11 | FR4 | CSV import dry-run validation | `POST /api/import/csv?dry_run=true` with 14-day sample CSV | `ok=true`, `valid_rows=56`, `imported_rows=0` | Automated (`test_csv_import_dry_run_and_commit`) |
| TC-12 | FR4 | CSV import commit | `POST /api/import/csv?dry_run=false` with 14-day sample CSV | `ok=true`, `imported + updated = 56` | Automated (`test_csv_import_dry_run_and_commit`) |
| TC-13 | FR5 | Model comparison beats baseline | Check `/api/analytics/overview` & `/api/forecasts/models` | All 4 models present; active model MAE < baseline MAE; `has_synthetic_data=true` | Automated (`test_models_beat_baseline_and_synthetic_flag`) |
| TC-14 | FR3 | Kitchen mobile entry (<2 min) | Open `/kitchen/log` on phone viewport, fill 4 numeric fields, tap Save | Saves meal actual cleanly with separate unserved & plate waste | Manual UI check |
| TC-15 | NFR | Model failure fallback | Remove/corrupt `.joblib` artifact and run `generate_forecasts_for_range` | Returns `prediction_source="fallback_avg"` using trailing 4-week same-weekday average | Manual / unit test |
| TC-16 | NFR | Open-Meteo sync offline fallback | Run `POST /api/weather/sync` without internet | Returns `{ok: false, ...}` cleanly without crashing or overwriting existing rows | Manual check |
