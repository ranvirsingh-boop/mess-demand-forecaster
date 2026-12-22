from __future__ import annotations

import logging
from datetime import date, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import get_settings
from .database import SessionLocal
from .services.forecasting import generate_forecasts_for_range, train_and_compare_models
from .services.weather import sync_weather_open_meteo

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def _daily_weather_job() -> None:
    db = SessionLocal()
    try:
        res = sync_weather_open_meteo(db)
        logger.info("Scheduled weather sync: %s", res)
    except Exception as exc:
        logger.warning("Scheduled weather sync error: %s", exc)
    finally:
        db.close()


def _weekly_retrain_job() -> None:
    db = SessionLocal()
    try:
        runs = train_and_compare_models(db)
        today = date.today()
        generate_forecasts_for_range(db, today, today + timedelta(days=7))
        logger.info("Scheduled weekly retrain finished (%d runs).", len(runs))
    except Exception as exc:
        logger.warning("Scheduled weekly retrain error: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    settings = get_settings()
    if not settings.enable_scheduler or scheduler.running:
        return

    tz = settings.campus_timezone or "Asia/Kolkata"
    scheduler.add_job(
        _daily_weather_job,
        CronTrigger(hour=5, minute=0, timezone=tz),
        id="daily_open_meteo_sync",
        replace_existing=True,
    )
    scheduler.add_job(
        _weekly_retrain_job,
        CronTrigger(day_of_week="sun", hour=2, minute=0, timezone=tz),
        id="weekly_model_retrain",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Background scheduler started (daily Open-Meteo sync + weekly model retrain).")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
