from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://portfolio_app@localhost:5432/portfolio"
    )
    google_client_id: str = ""
    allow_dev_admin_login: bool = False
    local_admin_proxy_token: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    gemini_models: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    model_timeout_seconds: float = Field(default=30, ge=1, le=120)
    media_storage_mode: Literal["repository", "s3"] = "repository"
    use_s3_media: bool = False
    s3_bucket_name: str = ""
    aws_region: str = "eu-central-1"
    s3_endpoint_url: str = ""
    cdn_base_url: str = ""
    grafana_public_url: str = "https://grafana.lbapps.dev"
    sns_topic_arn: str = ""

    @property
    def is_s3_media_enabled(self) -> bool:
        return self.use_s3_media or self.media_storage_mode == "s3"
