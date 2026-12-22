from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import SessionLocal, init_db
from .routers import actuals, admin, analytics, auth, forecasts, menus, student, weather
from .scheduler import start_scheduler, stop_scheduler
from .seed import seed_all_if_empty

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_all_if_empty(db)
    finally:
        db.close()
    start_scheduler()
    yield
    stop_scheduler()


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Meal demand forecasting, cooking quantity calculator, waste analytics, and student opt-out portal for college messes (VIT Chennai).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(menus.router)
app.include_router(actuals.router)
app.include_router(forecasts.router)
app.include_router(analytics.router)
app.include_router(student.router)
app.include_router(weather.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "campus": settings.campus_name}
