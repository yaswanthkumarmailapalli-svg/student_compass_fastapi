import os
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent


def _database_url() -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        value = "mysql+pymysql://root:YOUR_MYSQL_PASSWORD@127.0.0.1:3306/dropout_predictor"
    if not value.startswith(("mysql://", "mysql+pymysql://")):
        raise ValueError("Student Compass requires a MySQL DATABASE_URL.")
    return value


class Config:
    DATABASE_URL = _database_url()
    SC_CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "SC_CORS_ORIGINS",
            "http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    ]
    ENABLE_LIVE_EMAIL = os.getenv("ENABLE_LIVE_EMAIL", "false").strip().lower() in {"1", "true", "yes", "on"}
    COORDINATOR_EMAIL = os.getenv("COORDINATOR_EMAIL", "").strip()
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", os.getenv("SMTP_USERNAME", "")).strip()
    # Google displays app passwords in groups separated by spaces; SMTP expects the compact value.
    SMTP_PASSWORD = "".join(os.getenv("SMTP_PASSWORD", "").split())
    SMTP_FROM = os.getenv("SMTP_FROM", "").strip()
    SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls").strip().lower()
    _configured_smtp_provider = os.getenv("SMTP_PROVIDER", "custom").strip().lower()
    SMTP_PROVIDER = (
        "ethereal" if SMTP_HOST.lower() == "smtp.ethereal.email"
        else ("custom" if _configured_smtp_provider == "ethereal" else _configured_smtp_provider)
    )
