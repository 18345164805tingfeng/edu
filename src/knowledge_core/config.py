from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="KC_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    log_level: str = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = 8100

    database_url: str = "postgresql+asyncpg://knowledge:knowledge@127.0.0.1:54321/knowledge"
    database_admin_url: str = "postgresql+psycopg://knowledge:knowledge@127.0.0.1:54321/knowledge"
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_active_alias: str = "knowledge_active"
    local_model_base_url: str = "http://127.0.0.1:11434"
    classification_model: str = "qwen3.6:latest"
    classification_timeout_seconds: float = 180.0
    classification_max_chars: int = 12000

    data_dir: Path = Path("data")
    import_roots: list[Path] = Field(default_factory=list)
    max_import_size_bytes: int = 500 * 1024 * 1024
    max_parse_pages: int = 1000
    worker_lease_seconds: int = 300

    @property
    def originals_dir(self) -> Path:
        return self.data_dir / "originals"

    @property
    def normalized_dir(self) -> Path:
        return self.data_dir / "normalized"


@lru_cache
def get_settings() -> Settings:
    return Settings()
