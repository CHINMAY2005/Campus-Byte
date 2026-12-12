"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for CampusBite API."""

    APP_NAME: str = "CampusBite API"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite:///./campusbite.db"

    # Supports both JWT_SECRET (canonical) and JWT_SECRET_KEY (legacy alias)
    JWT_SECRET: str = Field(
        default="dev-only-change-me-in-production-use-32-plus-random-chars",
        validation_alias=AliasChoices("JWT_SECRET", "JWT_SECRET_KEY"),
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_EXPIRE_DAYS: int = 7

    # Supports both CORS_ORIGINS (plural) and CORS_ORIGIN (singular)
    CORS_ORIGINS: str = Field(
        default=(
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:5500,http://127.0.0.1:5500,http://localhost:8080"
        ),
        validation_alias=AliasChoices("CORS_ORIGINS", "CORS_ORIGIN"),
    )

    RATE_LIMIT_REQUESTS: int = 5
    RATE_LIMIT_WINDOW_SECONDS: int = 1

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    AI_REQUEST_PER_HOUR: int = 10

    ORDER_STALE_THRESHOLD_MINUTES: int = 60
    REMINDER_POLL_INTERVAL_SECONDS: int = 60

    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/campusbite.log"

    SEED_DEMO_DATA: bool = True

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    def get_sqlalchemy_database_url(self) -> str:
        """Normalize postgres:// or postgresql:// URLs to use psycopg v3 driver."""
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    def get_cors_origins(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        origins = []
        for raw in self.CORS_ORIGINS.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned:
                origins.append(cleaned)
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
