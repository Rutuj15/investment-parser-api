"""
Configuration management for Investment Parser API

This module handles all environment variables and application settings.
"""
from typing import Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    All sensitive data (API keys, passwords) should be stored in .env file
    and never committed to version control.
    """

    # API Keys
    GEMINI_API_KEY: str
    APOLLO_API_KEY: str
    GMAIL_USER: str
    GMAIL_APP_PASSWORD: str

    # Scraping Configuration
    SCRAPING_TIMEOUT: int = 30  # seconds
    MAX_RETRIES: int = 3
    RETRY_BACKOFF: float = 2.0  # exponential backoff multiplier

    # Rate Limiting
    APOLLO_RATE_LIMIT: int = 50  # requests per period (free tier)
    APOLLO_RATE_PERIOD: int = 60  # seconds

    # Parsing Configuration
    GEMINI_MODEL: str = "gemini-pro"
    SPACY_MODEL: str = "en_core_web_lg"
    CONFIDENCE_THRESHOLD: float = 0.7  # when to fallback to LLM

    # Email Configuration
    SMTP_SERVER: str = "smtp.gmail.com"
    SMTP_PORT: int = 465
    EMAIL_TIMEOUT: int = 30

    # Application Settings
    APP_NAME: str = "Investment Parser API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # CORS Settings (for frontend)
    ALLOWED_ORIGINS: list = ["http://localhost:8000", "http://127.0.0.1:8000"]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """
    Returns cached Settings instance.

    Uses lru_cache to ensure Settings is only instantiated once,
    improving performance and ensuring consistency.

    Returns:
        Settings: Application settings instance
    """
    return Settings()


# Convenience access
settings = get_settings()
