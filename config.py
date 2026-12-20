"""Application configuration for the Personal Finance Management System."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
UPLOAD_DIR = BASE_DIR / "uploads"
INSTANCE_DIR = BASE_DIR / "instance"


def _load_or_create_secret_key() -> str:
    """Load SECRET_KEY from environment or persist a generated key locally."""
    env_key = os.environ.get("SECRET_KEY")
    app_env = os.environ.get("APP_ENV", "development").lower()
    if app_env == "production":
        if not env_key or len(env_key) < 32:
            raise RuntimeError(
                "Production requires SECRET_KEY to be set to a value of at least 32 characters."
            )
        return env_key
    if env_key:
        return env_key
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    key_file = INSTANCE_DIR / ".secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored
    new_key = secrets.token_hex(32)
    key_file.write_text(new_key, encoding="utf-8")
    return new_key


class Config:
    """Base application configuration."""

    APP_NAME = "FinLedger"
    APP_ENV = os.environ.get("APP_ENV", "development").lower()
    DEBUG = APP_ENV == "development" and os.environ.get("FLASK_DEBUG", "0") == "1"
    TESTING = False

    SECRET_KEY = _load_or_create_secret_key()
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", str(DATABASE_DIR / "finance.db")
    )
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(UPLOAD_DIR))
    ALLOWED_EXTENSIONS = {"csv"}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get(
        "SESSION_COOKIE_SECURE", "1" if APP_ENV == "production" else "0"
    ) == "1"
    SESSION_COOKIE_NAME = "finledger_session"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    PASSWORD_RESET_EXPIRY_MINUTES = 30
    DEFAULT_PAGE_SIZE = 15
    MAX_LOGIN_ATTEMPTS = 10

    # Optional SMTP settings for forgot-password emails
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "1") == "1"
    MAIL_FROM = os.environ.get("MAIL_FROM", "no-reply@finledger.local")

    # Default currency catalog
    CURRENCIES = {
        "INR": {"symbol": "₹", "name": "Indian Rupee (INR)"},
        "USD": {"symbol": "$", "name": "US Dollar (USD)"},
        "EUR": {"symbol": "€", "name": "Euro (EUR)"},
        "GBP": {"symbol": "£", "name": "British Pound (GBP)"},
        "JPY": {"symbol": "¥", "name": "Japanese Yen (JPY)"},
        "AUD": {"symbol": "A$", "name": "Australian Dollar (AUD)"},
        "CAD": {"symbol": "C$", "name": "Canadian Dollar (CAD)"},
    }

    PAYMENT_METHODS = [
        "UPI",
        "Debit Card",
        "Credit Card",
        "Net Banking",
        "Cash",
        "Bank Transfer",
        "Cheque",
        "Auto Debit",
        "Other",
    ]

    INVESTMENT_CATEGORIES = [
        "Mutual Fund",
        "Stocks",
        "Fixed Deposit",
        "PPF / EPF",
        "Bonds",
        "Gold / SGB",
        "ETF",
        "Real Estate",
        "Other",
    ]

    INSURANCE_TYPES = [
        "Health",
        "Term Life",
        "Life / Endowment",
        "Vehicle",
        "Home",
        "Travel",
        "Other",
    ]

    PAYMENT_FREQUENCIES = ["Monthly", "Quarterly", "Half-Yearly", "Yearly"]


class TestConfig(Config):
    """Configuration for automated test runs."""

    TESTING = True
    APP_ENV = "testing"
    DEBUG = False
    SECRET_KEY = secrets.token_hex(32)
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = True
