"""Central settings for Phase 4 Dashboard & Bot."""
from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = ""
    admin_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    admin_password: str = "admin123"
    secret_key: str = "supersecretkey_phase4_dashboard"

    env: str = "dev"
    log_level: str = "INFO"
    log_json: bool = False
    database_url: str = "sqlite+aiosqlite:///./data/forwarder.db"
    api_host: str = "0.0.0.0"
    api_port: int = 8080

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v):
        if isinstance(v, str):
            return [int(x) for x in v.split(",") if x.strip()]
        return v

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("+aiosqlite", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
