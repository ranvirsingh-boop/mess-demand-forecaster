# MessPulse — College Mess Meal Demand Forecaster (VIT Chennai)

Web application and ML forecasting system that predicts meal-wise attendance (`breakfast`, `lunch`, `snacks`, `dinner`) at least one day ahead, converts forecasts into dish-level cooking quantities with a safety margin, records actual consumption and separated leftovers (unserved vs. plate waste), and compares model performance against the previous-week baseline.

> **Synthetic Data Notice:** The seeded 4-month dataset (`ml/data/mess_synthetic_4months.csv`, 480 meals, ~500 hostel residents) is **100% synthetic** (`is_synthetic = true`) for software testing and demonstration. It must not be used to claim real-world food waste reduction.

## Features (`FR1`–`FR11`)
- **FR1** Role-based login (`admin`, `manager`, `kitchen`, `student`) with `bcrypt` hashing and `JWT` auth (+ optional student self-registration).
- **FR2** Weekly menu template editor & meal instance generator.
- **FR3** Mobile-first `<2 min` kitchen meal logging (headcount, total prepared, unserved leftover, plate waste, shortage & unusual day flags).
- **FR4** CSV historical data import with dry-run validation & preview.
- **FR5** Time-split ML forecasting comparing **Linear Regression (Ridge)**, **Random Forest**, and **XGBoost** against **Same-Meal-Last-Week** baseline, with residual-quantile safety buffer (`q=0.96` default for `<5%` shortages), weekly retraining, archived model history, and automatic rolling-average fallback.
- **FR6** Printable dish-level cooking sheet: `planned_headcount × uptake_share × portion_per_person`.
- **FR7** Manager override of planned headcount with mandatory reason.
- **FR8** Recharts analytics dashboard (MAE vs baseline, MAPE, waste/diner, shortage rate, daily unserved vs plate waste, top wasted dishes).
- **FR9** Student portal for menu viewing, configurable-cutoff meal opt-out, and 1–5 star ratings (strictly aggregated counts exposed to forecasting/dashboards).
- **FR10** Anomaly alerts panel (`GET /api/analytics/alerts`) flagging high waste, high forecast errors, and shortage events.
- **FR11** Downloadable CSV report export (`GET /api/analytics/export/csv`) and printable PDF report (`PDF / Print`).
- **Weather Sync:** Automatic daily **Open-Meteo** sync configured for **VIT Chennai** (`12.84303, 80.15643`, `Asia/Kolkata`) with graceful offline fallback and manual entry support.

## Project Structure
```text
mess-demand-forecaster/
├── backend/              # FastAPI, SQLAlchemy (SQLite dev / PostgreSQL prod), ML service, pytest
├── frontend/             # React 18, Vite, TypeScript, Tailwind CSS, Recharts
├── ml/                   # Synthetic dataset generator, CSVs, model_comparison.ipynb
├── docs/                 # Data dictionary, UML diagrams, test cases
├── docker-compose.yml    # Full stack with PostgreSQL
└── .env.example
```

## Quick Start

### Option A — Local Development
1. **Backend:**
   ```bash
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```
   On first launch, the backend initializes SQLite (`backend/data/mess.db`), seeds demo users/dishes/menus/calendar + 4-month synthetic data, trains & compares all models, and generates upcoming 7-day forecasts.

2. **Frontend** (requires Node.js 18+):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open `http://localhost:5173`.

### Option B — Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```

### Option C — Cloud Deployment (Render Blueprint)
This repo includes [render.yaml](render.yaml) to deploy **PostgreSQL + FastAPI backend + React static site** in one Blueprint (Singapore region, closest to VIT Chennai):
1. Go to [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance**.
2. Connect `ranvirsingh-boop/mess-demand-forecaster` and click **Apply**.
3. If Render assigns different hostnames than `messpulse-api.onrender.com` / `messpulse-web.onrender.com`, update `VITE_API_URL` on `messpulse-web` (and redeploy) and `CORS_ORIGINS` on `messpulse-api`.

*(Alternatively, deploy `frontend/` to Vercel using [frontend/vercel.json](frontend/vercel.json) and set `VITE_API_URL` to your backend URL.)*

## Demo Accounts
| Role | Email | Password |
|---|---|---|
| Administrator | `admin@messpulse.in` | `Admin@123` |
| Mess Manager | `manager@messpulse.in` | `Manager@123` |
| Kitchen Staff | `kitchen@messpulse.in` | `Kitchen@123` |
| Student | `student@messpulse.in` | `Student@123` |

## Tests & Model Notebook
```bash
# Run automated backend tests (FR1, FR4, FR5, FR6, FR7, FR9)
pytest backend/tests/test_api.py -v

# Regenerate synthetic dataset
python ml/generate_synthetic_data.py

# Open model comparison notebook
jupyter notebook ml/model_comparison.ipynb
```

## Documentation
- [Data Dictionary](docs/data_dictionary.md)
- [UML Diagrams](docs/uml_diagrams.md)
- [Test Cases](docs/test_cases.md)
