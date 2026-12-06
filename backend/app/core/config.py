"""TraceLens application configuration.

Every setting is read from environment variables prefixed with ``TRACLENS_``
(see ``.env.example`` at the project root). Secrets must never be hardcoded;
``TRACLENS_SECRET_KEY`` and any integration API keys are supplied by the
operator (install.sh generates them on first install).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]  # backend/
PROJECT_DIR = BACKEND_DIR.parent                   # tracelens/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRACLENS_",
        env_file=str(PROJECT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- application -------------------------------------------------------
    app_name: str = "TraceLens"
    app_version: str = "1.0.0"
    environment: str = "production"  # development | production
    log_level: str = "INFO"

    # --- security ----------------------------------------------------------
    secret_key: str = "insecure-dev-secret-change-me"  # MUST be overridden
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720  # 12 hours
    bootstrap_admin_email: str = "admin@tracelens.local"
    bootstrap_admin_password: str = ""  # when empty, generated at first start

    # --- storage -----------------------------------------------------------
    data_dir: Path = BACKEND_DIR / "data"
    reports_dir: Path = BACKEND_DIR / "data" / "reports"
    database_url: str = ""  # empty -> SQLite file inside data_dir

    # --- networking / scanners ---------------------------------------------
    scanner_timeout_seconds: int = 15
    scanner_user_agent: str = "TraceLens/1.0 (authorized OSINT exposure audit)"
    scan_allowed_hosts: str = ""  # comma-separated allow-list; empty = any public host
    outbound_max_bytes: int = 2_000_000  # max response body bytes read

    # --- integrations (user-supplied; never hardcoded) ----------------------
    hibp_api_key: str = ""
    github_token: str = ""

    # --- server behaviour ---------------------------------------------------
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_per_minute: int = 120
    login_rate_limit_per_minute: int = 10
    max_body_bytes: int = 1_000_000
    demo_mode: bool = True  # seed a clearly-labeled sample workspace on first run
    worker_threads: int = 3

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{self.data_dir / 'tracelens.db'}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip().lower() for h in self.scan_allowed_hosts.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
