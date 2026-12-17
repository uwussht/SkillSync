"""Runtime configuration. Everything here comes from .env - nothing is hardcoded."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
PROJECT_DIR = BASE_DIR.parent                              # repo root


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_DIR / ".env", BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- demo / AI ---
    demo_mode: bool = True
    llm_provider: str = "openai_compatible"
    llm_base_url: str = "https://llm.alem.ai/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout: int = 60
    llm_max_retries: int = 2

    # --- storage ---
    database_url: str = "sqlite:///./skillsync.db"
    storage_dir: str = "./storage"
    soffice_bin: str = "soffice"
    docx_font: str = "DejaVu Sans"

    # --- demo defaults (data, not logic) ---
    default_region: str = "Atyrau"
    default_specialty: str = "Industrial Automation"
    default_language: str = "ru"

    # --- serving ---
    # Comma-separated browser origins allowed to call the API. Behind the
    # bundled nginx the frontend is same-origin, so this stays empty there.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    seed_on_startup: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        """Allowed browser origins.

        A platform that fills this in from another service often gives a bare
        hostname, so an entry without a scheme is read as https.
        """
        origins = []
        for raw in self.cors_origins.split(","):
            origin = raw.strip().rstrip("/")
            if not origin:
                continue
            if "://" not in origin:
                origin = f"https://{origin}"
            origins.append(origin)
        return origins

    @property
    def resolved_database_url(self) -> str:
        """Make a relative sqlite path absolute, so the DB does not depend on cwd."""
        url = self.database_url
        prefix = "sqlite:///"
        if url.startswith(prefix):
            raw = url[len(prefix):]
            if raw and not raw.startswith("/"):
                return prefix + str((BASE_DIR / raw).resolve())
        return url

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
