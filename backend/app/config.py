"""Application settings, read from environment variables / the .env file."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Names are deliberately LLM_*, not CLAUDE_*: tools such as Claude Code export CLAUDE_*
    # variables into the shell, which would otherwise silently override these settings.
    llm_mode: Literal["mock", "claude"] = "mock"
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"

    database_url: str = f"sqlite:///{(REPO_ROOT / 'complyx.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Login (JWT). Set your own JWT_SECRET in .env for anything beyond a local demo.
    jwt_secret: str = "complyx-local-demo-secret-change-me-in-env-file"
    jwt_expire_minutes: int = 480          # 8 hours
    password_hash_iterations: int = 310_000
    show_demo_accounts: bool = True        # login page lists the demo usernames/passwords

    data_dir: Path = REPO_ROOT / "data"
    upload_dir: Path = REPO_ROOT / "data" / "uploads"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
