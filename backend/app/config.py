from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")
    database_url: SecretStr = SecretStr("postgresql+psycopg://portfolio_app@localhost:5432/portfolio")
    migration_database_url: SecretStr = SecretStr("")
    google_client_id: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    gemini_models: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    model_timeout_seconds: float = Field(default=30, ge=1, le=120)

