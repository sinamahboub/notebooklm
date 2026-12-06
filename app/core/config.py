"""Application settings, loaded from the environment / .env file.

No secrets live in code: every value comes from the environment, with a
safe local default. ``.env`` itself is git-ignored.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NotebookLM"
    debug: bool = False
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'notebooklm.db'}"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:0.5b-instruct"
    ollama_timeout_seconds: float = 60.0
    data_dir: Path = BASE_DIR / "data"


@lru_cache
def get_settings() -> Settings:
    return Settings()
