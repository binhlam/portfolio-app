from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_ROOT.parent / ".env"
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
THINKING_LEVELS = ("minimal", "low", "medium", "high")


def parse_model_specs(value: str, field: str = "model list") -> list[tuple[str, str | None]]:
    """Parse "model[:thinking_level],..." into (model, level) pairs; no level keeps the model default."""
    specs: list[tuple[str, str | None]] = []
    for part in value.split(","):
        name, _, level = part.strip().partition(":")
        name, level = name.strip(), level.strip().lower()
        if not name:
            continue
        if level and level not in THINKING_LEVELS:
            raise ValueError(f"{field}: unknown thinking level '{level}' for {name}; use one of {', '.join(THINKING_LEVELS)}")
        specs.append((name, level or None))
    return specs


class Settings(BaseSettings):
    # Native runs read the same root file as Compose. Docker receives its contents
    # as process environment; no environment file is copied into the image.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)

    app_env: Literal["local", "production", "test"]
    db_host: NonBlank
    db_port: int = Field(ge=1, le=65535)
    postgres_user: NonBlank
    db_password: SecretStr = Field(min_length=1)
    postgres_db: NonBlank
    migration_db_user: str = ""
    migration_db_password: SecretStr = SecretStr("")

    google_client_id: str = ""
    allow_dev_admin_login: bool = False
    local_admin_proxy_token: SecretStr = SecretStr("")
    # Gemini stays the default until an Anthropic key is provisioned; switch with AI_PROVIDER=anthropic.
    ai_provider: Literal["gemini", "anthropic"] = "gemini"
    gemini_api_key: SecretStr = SecretStr("")
    # Visitor questions answered per UTC day across the whole site; 0 turns the limit off.
    chat_daily_limit: int = Field(default=200, ge=0)
    gemini_models: NonBlank = "gemini-3.8-flash,gemini-3.6-flash"
    # Per-agent model order; empty means "use GEMINI_MODELS". Each entry may carry a thinking
    # level, e.g. "gemini-3.5-flash-lite,gemini-3.8-flash:low".
    visitor_gemini_models: str = ""
    admin_gemini_models: str = ""
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: NonBlank = "claude-opus-5-5"
    # Agent observability in Langfuse; off unless both keys are set. The base URL is the region
    # (cloud.langfuse.com is the EU region); the project URL is where Admin "Agent Observability" opens.
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_project_url: str = ""
    model_timeout_seconds: float = Field(default=60, ge=1, le=120)
    chat_provider_timeout_seconds: float = Field(default=20, ge=1, le=60)
    chat_total_timeout_seconds: float = Field(default=50, ge=2, le=75)
    chat_model_attempts: int = Field(default=3, ge=1, le=4)
    chat_model_cooldown_seconds: float = Field(default=30, ge=1, le=300)
    media_storage_mode: Literal["repository", "s3"] = "repository"
    use_s3_media: bool = False
    s3_bucket_name: str = ""
    aws_region: str = "eu-central-1"
    s3_endpoint_url: str = ""
    cdn_base_url: str = ""
    grafana_public_url: str = ""
    sns_topic_arn: str = ""
    redis_url: SecretStr = SecretStr("")
    cache_ttl_seconds: int = Field(default=28800, ge=1, le=604800)

    @property
    def gemini_model_list(self) -> list[str]:
        return [name for name, _ in parse_model_specs(self.gemini_models)]

    @property
    def visitor_model_specs(self) -> list[tuple[str, str | None]]:
        """Visitor chat models in fallback order, each with an optional thinking level."""
        return parse_model_specs(self.visitor_gemini_models or self.gemini_models)

    @property
    def admin_model_specs(self) -> list[tuple[str, str | None]]:
        """Admin Agent models in fallback order, each with an optional thinking level."""
        return parse_model_specs(self.admin_gemini_models or self.gemini_models)

    @model_validator(mode="after")
    def validate_operating_mode(self):
        for field in ("gemini_models", "visitor_gemini_models", "admin_gemini_models"):
            value = getattr(self, field)
            if value.strip() and not any(part.strip() for part in value.split(",")):
                raise ValueError(f"{field} must contain at least one model ID")
            parse_model_specs(value, field)
        if self.app_env == "production" and (
            self.allow_dev_admin_login or self.local_admin_proxy_token.get_secret_value()
        ):
            raise ValueError(
                "Production requires ALLOW_DEV_ADMIN_LOGIN=false and an empty LOCAL_ADMIN_PROXY_TOKEN"
            )
        if bool(self.migration_db_user) != bool(self.migration_db_password.get_secret_value()):
            raise ValueError("MIGRATION_DB_USER and MIGRATION_DB_PASSWORD must be supplied together")
        return self

    def _database_url(self, username: str, password: SecretStr) -> SecretStr:
        return SecretStr(URL.create(
            "postgresql+psycopg",
            username=username,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False))

    @property
    def database_url(self) -> SecretStr:
        return self._database_url(self.postgres_user, self.db_password)

    @property
    def migration_database_url(self) -> SecretStr:
        if self.migration_db_user:
            return self._database_url(self.migration_db_user, self.migration_db_password)
        return self.database_url

    @property
    def is_s3_media_enabled(self) -> bool:
        return self.use_s3_media or self.media_storage_mode == "s3"
