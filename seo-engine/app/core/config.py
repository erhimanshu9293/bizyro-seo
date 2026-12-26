"""Application settings loaded from environment variables."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for FastAPI, MySQL, Redis, Celery, and recovery."""

    APP_NAME: str = "Bizyro AI SEO Automation"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # MySQL (compatible with external persistent MySQL 8 services)
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_DATABASE: str = "bizyro_seo"
    MYSQL_USER: str = "bizyro_user"
    MYSQL_PASSWORD: str = "change-me-db-password"
    DATABASE_URL: str = (
        "mysql+pymysql://bizyro_user:change-me-db-password@localhost:3306/bizyro_seo"
    )

    # Redis & Celery (compatible with external persistent Redis services)
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Central Scheduler (Celery Beat)
    SCHEDULER_TIMEZONE: str = "Asia/Kolkata"
    CELERY_MAX_RETRIES: int = 3

    # Runtime Startup Recovery (e.g., Google Colab / ephemeral restarts)
    STARTUP_RECOVERY_ENABLED: bool = True
    STARTUP_CATCHUP_POLICY: Literal[
        "skip", "recover_pending_only", "recover_and_catchup"
    ] = "recover_and_catchup"

    # Internal Auth & Credential Encryption
    SEO_ENGINE_API_KEY: str = "change-me-internal-api-key"
    CREDENTIAL_ENCRYPTION_KEY: str = ""

    # OAuth Provider Credentials & Security
    ALLOWED_OAUTH_REDIRECT_URIS: str = "http://localhost:4000/api/connections/callback,http://localhost:3000/integrations/callback"
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    PAGESPEED_INSIGHTS_API_KEY: str = ""

    # Notifications (Email SMTP & Msggo WhatsApp)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@bizyro.ai"
    MSGGO_API_URL: str = ""
    MSGGO_API_KEY: str = ""
    OWNER_WHATSAPP_TO: str = ""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
