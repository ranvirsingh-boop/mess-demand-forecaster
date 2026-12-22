# UML Diagrams — College Mess Meal Demand Forecaster (VIT Chennai)

## 1. Use-Case Diagram

```mermaid
flowchart LR
    Admin["Administrator"]
    Manager["Mess Manager"]
    Kitchen["Kitchen Staff"]
    Student["Student"]

    subgraph System["MessPulse Web Application"]
        UC1["Manage Users & Roles"]
        UC2["Manage Dishes, Portions & Uptake"]
        UC3["Manage Academic Calendar & Settings"]
        UC4["Edit Weekly Menu"]
        UC5["Import Past Records (CSV)"]
        UC6["View Forecasts & Ranges"]
        UC7["Override Planned Headcount"]
        UC8["View Cooking Sheet"]
        UC9["Log Headcount & Waste (<2 min)"]
        UC10["View Waste & Accuracy Dashboard"]
        UC11["Retrain Models & Sync Weather"]
        UC12["Skip Meal Before Cut-off"]
        UC13["Rate Completed Meal"]
    end

    Admin --> UC1
    Admin --> UC2
    Admin --> UC3
    Admin --> UC4
    Admin --> UC5
    Admin --> UC11

    Manager --> UC4
    Manager --> UC5
    Manager --> UC6
    Manager --> UC7
    Manager --> UC8
    Manager --> UC10
    Manager --> UC11

    Kitchen --> UC8
    Kitchen --> UC9

    Student --> UC12
    Student --> UC13
```

## 2. Forecast & Cooking Sheet Sequence Diagram

```mermaid
sequenceDiagram
    participant S as Student
    participant M as Mess Manager
    participant K as Kitchen Staff
    participant API as FastAPI Backend
    participant ML as Forecasting Service
    participant DB as Database (SQLite/PostgreSQL)
    participant W as Open-Meteo API

    Note over API,W: Daily scheduled job (05:00 IST)
    API->>W: GET daily forecast (VIT Chennai 12.84303, 80.15643)
    W-->>API: temp_mean_c, rainfall_mm
    API->>DB: Upsert weather_daily

    S->>API: PUT /api/opt-outs/{meal_id} (before cut-off)
    API->>DB: Upsert student_opt_outs (individual stored only for cut-off/uniqueness)

    M->>API: POST /api/forecasts/generate
    API->>DB: Read meals, calendar, weather, aggregate opt-out counts
    API->>ML: Predict with active model artifact
    alt Model available
        ML-->>API: predicted, range_low, range_high, p85 safety buffer
    else Artifact missing / error
        ML-->>API: fallback_avg (trailing 4-week same weekday & meal)
    end
    API->>DB: Save forecasts

    M->>API: POST /api/forecasts/{meal_id}/override (optional, with reason)
    API->>DB: Save manager_overrides

    K->>API: GET /api/forecasts/{meal_id}/cooking-sheet
    API->>DB: Fetch effective planned headcount & meal dishes
    API-->>K: qty = planned × uptake_share × portion_per_person

    K->>API: POST /api/actuals (headcount, prepared, unserved, plate waste)
    API->>DB: Save meal_actuals
```

## 3. Data Flow Architecture

```mermaid
flowchart LR
    UI["React + Recharts Frontend"] -->|"JWT + JSON"| FASTAPI["FastAPI Routers"]
    FASTAPI --> SVC["Services (Forecasting, Cooking Sheet, CSV Import, Weather)"]
    SVC --> ORM["SQLAlchemy ORM"]
    ORM --> DB[("SQLite (dev) / PostgreSQL (prod)")]
    SVC --> REG["Model Registry (.joblib artifacts)"]
    SCHED["APScheduler"] --> SVC
```
