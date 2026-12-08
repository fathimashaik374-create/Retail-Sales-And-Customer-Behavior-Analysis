"""Application configuration module for Retail Sales and Customer Behavior Analysis."""
import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Central configuration class backed by environment variables."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "retail-analytics-dev-secret-2026")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # MySQL configuration
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", 3306))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "retail_analytics_db")

    # Directory paths
    DATASETS_DIR = os.path.join(BASE_DIR, "datasets")
    MODELS_DIR = os.path.join(BASE_DIR, "models")
    REPORTS_DIR = os.path.join(BASE_DIR, "reports")
    CLEANED_DIR = os.path.join(REPORTS_DIR, "cleaned")
    UPLOADS_DIR = os.path.join(DATASETS_DIR, "uploads")
    STATIC_DIR = os.path.join(BASE_DIR, "static")

    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB upload limit
    ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls"}

    @staticmethod
    def ensure_directories():
        """Ensure runtime directories exist."""
        for folder in (
            Config.DATASETS_DIR,
            Config.MODELS_DIR,
            Config.REPORTS_DIR,
            Config.CLEANED_DIR,
            Config.UPLOADS_DIR,
        ):
            os.makedirs(folder, exist_ok=True)
