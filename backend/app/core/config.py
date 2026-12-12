"""Application configuration and runtime settings for RecallGuard."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed environment configuration loaded from .env and OS environment."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RecallGuard"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"

    # GroqCloud AI configuration (kept strictly server-side)
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-120b"
    GROQ_STT_MODEL: str = "whisper-large-v3"

    # MongoDB configuration
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "recallguard"
    ALLOW_IN_MEMORY_FALLBACK: bool = True

    # Security & upload configuration
    MAX_UPLOAD_SIZE_MB: int = 25
    JWT_SECRET_KEY: str = "recallguard-dev-local-jwt-secret-key-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Optional speaker diarization credentials
    HF_DIARIZATION_TOKEN: str = ""
    PYANNOTE_MODEL: str = "pyannote/speaker-diarization-3.1"

    # Storage paths
    STORAGE_ROOT: str = str(BACKEND_DIR / "storage")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Runtime mutable settings (never stores secrets or API keys)
class RuntimePreferences:
    """In-process runtime preferences synchronized with user settings endpoint."""

    def __init__(self, settings: Settings):
        self.external_ai_enabled: bool = True
        self.groq_chat_model: str = settings.GROQ_CHAT_MODEL
        self.groq_stt_model: str = settings.GROQ_STT_MODEL
        self.require_human_review_for_reports: bool = True
        self.diarization_mode: str = "auto"  # auto | pyannote | energy_vad | disabled


_runtime_prefs: RuntimePreferences | None = None


def get_runtime_prefs() -> RuntimePreferences:
    global _runtime_prefs
    if _runtime_prefs is None:
        _runtime_prefs = RuntimePreferences(get_settings())
    return _runtime_prefs
