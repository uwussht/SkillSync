"""AI layer configuration. Provider and key come from .env, never from code."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

AI_DIR = Path(__file__).resolve().parent
# Where recorded answers live. AI_CACHE_DIR lets a rehearsal of the recording write
# somewhere else, so a dry run against a stub provider cannot leave answers the model
# never gave in the cache the demo replays.
CACHE_DIR = Path(os.environ.get("AI_CACHE_DIR") or AI_DIR / "cache")
DATA_DIR = AI_DIR / "data"


def _truthy(value: str | None) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Provider is swappable: any OpenAI-compatible chat/completions endpoint.
    llm_provider: str = Field(default="openai_compatible", alias="LLM_PROVIDER")
    llm_base_url: str = Field(default="https://llm.alem.ai/v1", alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    llm_timeout_s: float = Field(default=60.0, alias="LLM_TIMEOUT_S")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_temperature: float = Field(default=0.1, alias="LLM_TEMPERATURE")

    # DEMO_MODE replays recorded responses so the demo works with no network.
    # True, to match app/config.py. The two layers read the same DEMO_MODE, so a
    # .env makes them agree - but with no .env they used to disagree, this layer
    # calling the model while the API replayed its demo answers.
    demo_mode: bool = Field(default=True, alias="DEMO_MODE")
    ai_record: bool = Field(default=False, alias="AI_RECORD")

    default_lang: str = Field(default="ru", alias="DEFAULT_LANG")

    @property
    def enabled(self) -> bool:
        """True when a real call is possible."""
        return bool(self.llm_api_key) and not self.demo_mode


@lru_cache
def get_settings() -> AISettings:
    s = AISettings()
    # env wins over cached instance in tests that monkeypatch os.environ directly
    if "DEMO_MODE" in os.environ:
        s.demo_mode = _truthy(os.environ["DEMO_MODE"])
    return s


def reset_settings_cache() -> None:
    get_settings.cache_clear()
