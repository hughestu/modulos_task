"""
Application configuration.

Loads and validates environment variables from `.env` at import time, so a
missing or malformed value fails the process on startup rather than on first use.

Exports:
    cfg: the `Settings` instance used across the app.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvType(StrEnum):
    local = "local"
    prod = "prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        # A bad or unknown setting must never print its value: it may be a secret.
        hide_input_in_errors=True,
    )

    APP_ENV: EnvType = EnvType.local

    # === Database ===
    # The SQLite file. Alembic creates it (and its folder) on `alembic upgrade head`.
    DATABASE_PATH: Path = Path("data/modulos_task.db")
    # The EU AI Act quotes the classifier cites (built by tools/eu_ai_act).
    LEGAL_DATA_DIR: Path = Path("data")

    # === LLM (LangChain) ===
    # `<provider>:<model>`, as LangChain's `init_chat_model` takes it. Another
    # provider also needs its LangChain package installed.
    LLM_MODEL: str = "openai:gpt-6.2-sol"
    LLM_API_KEY: SecretStr
    # Room for the model's thinking as well as its answer.
    LLM_MAX_TOKENS: int = 16000

    @property
    def is_local(self) -> bool:
        return self.APP_ENV == EnvType.local

    @property
    def database_url_async(self) -> str:
        """SQLAlchemy URL for the app (aiosqlite driver)."""
        return f"sqlite+aiosqlite:///{self.DATABASE_PATH.as_posix()}"

    @property
    def database_url_alembic(self) -> str:
        """SQLAlchemy URL for Alembic (stdlib sqlite3 driver)."""
        return f"sqlite:///{self.DATABASE_PATH.as_posix()}"


cfg = Settings()  # pyright: ignore[reportCallIssue]
