from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MessPulse — College Mess Meal Demand Forecaster"
    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'data' / 'mess.db').as_posix()}"
    secret_key: str = "dev-change-me-to-a-long-random-secret-key-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Campus location (VIT Chennai) for automatic daily Open-Meteo sync
    campus_name: str = "VIT Chennai"
    campus_lat: float | None = 12.84303
    campus_lon: float | None = 80.15643
    campus_timezone: str = "Asia/Kolkata"

    mess_capacity: int = 500
    target_shortage_quantile: float = 0.96

    enable_scheduler: bool = True
    auto_seed_demo_data: bool = True
    show_demo_credentials: bool = True

    models_dir: str = str(BACKEND_ROOT / "models_store")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_database_url(self) -> str:
        url = self.database_url.strip()
        # Normalize Render/Railway postgres:// and postgresql:// URLs to SQLAlchemy psycopg3 driver
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        # Resolve relative sqlite:///./data/mess.db against backend/ so cwd never splits DB files
        if url.startswith("sqlite:///./"):
            rel = url[len("sqlite:///./"):]
            return f"sqlite:///{(BACKEND_ROOT / rel).as_posix()}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
