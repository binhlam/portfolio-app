import io
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.config import ENV_FILE, Settings


@pytest.fixture(autouse=True)
def connection_components(monkeypatch):
    values = {
        "APP_ENV": "test", "DB_HOST": "127.0.0.1", "DB_PORT": "5432",
        "POSTGRES_USER": "fixture_user", "DB_PASSWORD": "fixture-password",
        "POSTGRES_DB": "fixture_test", "ALLOW_DEV_ADMIN_LOGIN": "false",
        "LOCAL_ADMIN_PROXY_TOKEN": "", "MIGRATION_DB_USER": "", "MIGRATION_DB_PASSWORD": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_model_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "  gemini-test-flash  ")
    assert Settings(_env_file=None).gemini_models == "gemini-test-flash"


def test_process_environment_overrides_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / "model.env"
    env_file.write_text("GEMINI_MODELS=file-model\n")
    monkeypatch.setenv("GEMINI_MODELS", "process-model")
    assert Settings(_env_file=env_file).gemini_models == "process-model"


@pytest.mark.parametrize("value", ["", "   "])
def test_missing_or_blank_model_is_rejected(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GEMINI_MODELS", raising=False)
    else:
        monkeypatch.setenv("GEMINI_MODELS", value)
    with pytest.raises(ValidationError) as captured:
        Settings(_env_file=None)
    assert captured.value.errors()[0]["loc"] == ("gemini_models",)


def test_media_storage_defaults_to_repository(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "gemini-test-flash")
    monkeypatch.delenv("MEDIA_STORAGE_MODE", raising=False)
    monkeypatch.delenv("USE_S3_MEDIA", raising=False)
    settings = Settings(_env_file=None)
    assert settings.media_storage_mode == "repository"
    assert settings.is_s3_media_enabled is False


def test_media_storage_switches_to_s3_via_env_flag(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "gemini-test-flash")
    monkeypatch.setenv("MEDIA_STORAGE_MODE", "s3")
    assert Settings(_env_file=None).is_s3_media_enabled is True

    monkeypatch.setenv("MEDIA_STORAGE_MODE", "repository")
    monkeypatch.setenv("USE_S3_MEDIA", "true")
    assert Settings(_env_file=None).is_s3_media_enabled is True


def test_media_storage_adapter_repository_vs_s3(tmp_path):
    repo_adapter = MediaStorageAdapter(use_s3=False, local_upload_dir=tmp_path)
    res = repo_adapter.store_media("sample.png", "image/png", io.BytesIO(b"png-bytes"))
    assert res == {"url": "/api/media/sample.png", "storage": "repository"}
    assert (tmp_path / "sample.png").read_bytes() == b"png-bytes"

    sample_project = {
        "id": "p1",
        "thumbnail": "/images/thumb.png",
        "body_html": '<figure><a href="/images/diagram.png" target="_blank"><img src="/images/diagram.png" alt="diag"/></a></figure>',
    }
    assert repo_adapter.resolve_project_dict(sample_project) == sample_project

    mock_s3 = MagicMock()
    s3_adapter = MediaStorageAdapter(
        use_s3=True,
        s3_bucket_name="portfolio-media-prod",
        aws_region="eu-central-1",
        cdn_base_url="https://cdn.example.dev",
        s3_client=mock_s3,
    )
    s3_res = s3_adapter.store_media("cloud.png", "image/png", io.BytesIO(b"cloud-bytes"))
    assert s3_res == {"url": "https://cdn.example.dev/images/cloud.png", "storage": "s3"}
    mock_s3.upload_fileobj.assert_called_once()

    resolved = s3_adapter.resolve_project_dict(sample_project)
    assert resolved["thumbnail"] == "https://cdn.example.dev/images/thumb.png"
    assert (
        resolved["body_html"]
        == '<figure><a href="https://cdn.example.dev/images/diagram.png" target="_blank"><img src="https://cdn.example.dev/images/diagram.png" alt="diag"/></a></figure>'
    )

    localstack_adapter = MediaStorageAdapter(
        use_s3=True,
        s3_bucket_name="portfolio-media-prod",
        s3_endpoint_url="http://localhost:4566",
        s3_client=mock_s3,
    )
    assert localstack_adapter.remote_base_url == "http://localhost:4566/portfolio-media-prod"


@pytest.mark.parametrize("enabled,host,peer,supplied,expected", [
    (True, "localhost", "172.20.0.3", "a" * 64, True),
    (True, "localhost", "172.20.0.3", "forged", False),
    (True, "localhost", "172.20.0.3", "", False),
    (False, "localhost", "172.20.0.3", "a" * 64, False),
    (True, "portfolio.lbapps.dev", "172.20.0.3", "a" * 64, False),
    (True, "localhost", "127.0.0.1", "", True),
])
def test_development_login_requires_loopback_or_private_local_proxy(enabled, host, peer, supplied, expected):
    from types import SimpleNamespace

    from app.adapters.inbound.http.admin_session import local_dev_enabled

    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(allow_dev_admin_login=enabled, local_admin_proxy_token="a" * 64)),
        url=SimpleNamespace(hostname=host), client=SimpleNamespace(host=peer),
        headers={"x-portfolio-local-proxy": supplied, "x-forwarded-for": "127.0.0.1"},
    )
    assert local_dev_enabled(request) is expected


def test_native_configuration_uses_the_single_root_file():
    from pathlib import Path

    assert ENV_FILE == Path(__file__).resolve().parents[3] / ".env"


def test_python_builds_url_from_components_and_escapes_credentials(monkeypatch):
    from sqlalchemy.engine import make_url

    password = "fixture:@/$ #?%ü"
    monkeypatch.setenv("DB_PASSWORD", password)
    monkeypatch.setenv("POSTGRES_USER", "fixture@user")
    monkeypatch.setenv("DB_HOST", "::1")
    monkeypatch.setenv("DB_PORT", "5544")
    monkeypatch.setenv("GEMINI_MODELS", "fixture")
    # Retired URL variables cannot override the canonical connection components.
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://stale@wrong/stale")
    monkeypatch.setenv("DOCKER_DATABASE_URL", "postgresql+psycopg://stale@wrong/stale")
    settings = Settings(_env_file=None)
    parsed = make_url(settings.database_url.get_secret_value())
    assert (parsed.host, parsed.port, parsed.username, parsed.password, parsed.database) == (
        "::1", 5544, "fixture@user", password, "fixture_test",
    )
    assert password not in repr(settings)
    assert password not in str(settings.database_url)


@pytest.mark.parametrize("key", ["APP_ENV", "DB_HOST", "DB_PORT", "POSTGRES_USER", "DB_PASSWORD", "POSTGRES_DB"])
def test_connection_keys_are_required_without_hidden_compose_defaults(monkeypatch, key):
    monkeypatch.setenv("GEMINI_MODELS", "fixture")
    monkeypatch.delenv(key)
    with pytest.raises(ValidationError) as captured:
        Settings(_env_file=None)
    assert key.lower() in {error["loc"][0] for error in captured.value.errors()}


@pytest.mark.parametrize("port", ["0", "65536", "not-a-number"])
def test_invalid_database_port_is_rejected(monkeypatch, port):
    monkeypatch.setenv("GEMINI_MODELS", "fixture")
    monkeypatch.setenv("DB_PORT", port)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize("flag,token", [("true", ""), ("false", "fixture-private-token")])
def test_production_rejects_local_login_instead_of_overriding_env(monkeypatch, flag, token):
    monkeypatch.setenv("GEMINI_MODELS", "fixture")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOW_DEV_ADMIN_LOGIN", flag)
    monkeypatch.setenv("LOCAL_ADMIN_PROXY_TOKEN", token)
    with pytest.raises(ValidationError, match="Production requires") as captured:
        Settings(_env_file=None)
    assert "fixture-private-token" not in str(captured.value)
    assert "fixture-password" not in str(captured.value)


def test_production_preserves_explicit_env_values(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("GEMINI_MODELS", "my-production-model")
    monkeypatch.setenv("MODEL_TIMEOUT_SECONDS", "77")
    settings = Settings(_env_file=None)
    assert settings.model_timeout_seconds == 77
    assert settings.gemini_models == "my-production-model"
    assert settings.allow_dev_admin_login is False


def test_migrations_use_explicit_owner_components_without_changing_runtime(monkeypatch):
    from sqlalchemy.engine import make_url

    monkeypatch.setenv("GEMINI_MODELS", "fixture")
    monkeypatch.setenv("MIGRATION_DB_USER", "owner")
    monkeypatch.setenv("MIGRATION_DB_PASSWORD", "fixture-owner:@/")
    settings = Settings(_env_file=None)
    assert make_url(settings.database_url.get_secret_value()).username == "fixture_user"
    migration = make_url(settings.migration_database_url.get_secret_value())
    assert migration.username == "owner"
    assert migration.password == "fixture-owner:@/"
    monkeypatch.setenv("MIGRATION_DB_PASSWORD", "")
    with pytest.raises(ValidationError, match="must be supplied together"):
        Settings(_env_file=None)


@pytest.mark.parametrize("mode", ["local", "production"])
def test_local_login_helper_respects_mode_and_reuses_quoted_token(tmp_path, mode):
    import subprocess
    import sys
    from pathlib import Path

    root = tmp_path
    scripts = root / "backend/scripts"
    scripts.mkdir(parents=True)
    source = Path(__file__).resolve().parents[2] / "scripts/configure_docker_local_admin.py"
    script = scripts / source.name
    script.write_text(source.read_text())
    token = "a" * 64
    env_file = root / ".env"
    original = f"APP_ENV='{mode}'\nLOCAL_ADMIN_PROXY_TOKEN='{token}'\nALLOW_DEV_ADMIN_LOGIN=false\n"
    env_file.write_text(original)
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert token not in result.stdout + result.stderr
    if mode == "production":
        assert result.returncode != 0
        assert env_file.read_text() == original
    else:
        assert result.returncode == 0
        assert "ALLOW_DEV_ADMIN_LOGIN=true" in env_file.read_text()
        assert f"LOCAL_ADMIN_PROXY_TOKEN={token}" in env_file.read_text()



def test_default_model_order_and_environment_override(monkeypatch):
    monkeypatch.delenv("GEMINI_MODELS", raising=False)
    assert Settings(_env_file=None).gemini_models == "gemini-3.8-flash,gemini-3.6-flash"
    monkeypatch.setenv("GEMINI_MODELS", "custom-primary,custom-standby")
    assert Settings(_env_file=None).gemini_models == "custom-primary,custom-standby"


def test_comma_only_model_configuration_rejected(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", ", ,")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_ai_provider_defaults_to_gemini(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.ai_provider == "gemini"
    assert settings.anthropic_model == "claude-opus-5-5"


def test_gemini_models_are_split_for_adapters(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", " first , second ,")
    assert Settings(_env_file=None).gemini_model_list == ["first", "second"]


def test_anthropic_provider_and_model_are_read(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_MODEL", "  claude-test-model  ")
    settings = Settings(_env_file=None)
    assert (settings.ai_provider, settings.anthropic_model) == ("anthropic", "claude-test-model")


@pytest.mark.parametrize(("name", "value"), [("AI_PROVIDER", "openai"), ("ANTHROPIC_MODEL", "  ")])
def test_invalid_ai_provider_settings_are_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
