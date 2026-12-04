"""Settings loaded from the environment and the root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_ignore_empty=True, extra="ignore")

    llm_provider: Literal["auto", "mock", "openai", "gemini"] = "auto"
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-3.5-flash-lite"
    data_gov_in_api_key: SecretStr | None = None
    weather_provider: str = "open-meteo"
    weather_api_key: SecretStr | None = None
    frontend_origin: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
