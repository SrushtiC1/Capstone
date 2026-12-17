from __future__ import annotations

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BakeFlow AI"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "sqlite:///./bakeflow.db"

    business_date: str = "2026-12-16"
    timezone: str = "Asia/Kolkata"
    max_daily_cake_kg: float = 4.0
    notice_hours: int = 24

    ai_provider: str = "gemini"  # gemini | openai | auto | fallback
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_ai_provider(self) -> str:
        provider = (self.ai_provider or "gemini").lower().strip()
        if provider == "gemini":
            return "gemini" if self.gemini_api_key.strip() else "rule_fallback"
        if provider == "openai":
            return "openai" if self.openai_api_key.strip() else "rule_fallback"
        if provider == "auto":
            if self.gemini_api_key.strip():
                return "gemini"
            if self.openai_api_key.strip():
                return "openai"
        return "rule_fallback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
