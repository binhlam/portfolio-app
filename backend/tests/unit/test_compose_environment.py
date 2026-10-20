"""Single-file Compose contract; all values are disposable fixtures, never host .env.

RUN_COMPOSE_ENV_DOCKER_TESTS=1 also checks a real network-isolated container lifecycle.
No Portfolio container, application volume or AWS service is used.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from app.config import Settings

ROOT = Path(__file__).resolve().parents[3]
DOCKER = shutil.which("docker")
pytestmark = pytest.mark.skipif(not DOCKER, reason="Docker Compose CLI is required")


def run(*arguments):
    # Do not inherit feature values/credentials from the test runner's environment.
    environment = {key: os.environ[key] for key in ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT") if key in os.environ}
    result = subprocess.run([DOCKER, *arguments], env=environment, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture(params=["docker-compose.yml", "docker-compose.prod.yml"])
def stack(request, tmp_path):
    source = ROOT / request.param
    compose = tmp_path / "compose.yml"
    compose.write_text(source.read_text())
    env_file = tmp_path / ".env"
    env_file.write_text("DB_PASSWORD=fixture-password\nGEMINI_MODELS=fixture\n")
    args = ["compose", "--env-file", str(env_file), "-f", str(compose)]
    return args, env_file, request.param.endswith(".prod.yml")


def render(args):
    return json.loads(run(*args, "config", "--format", "json"))["services"]


def test_new_keys_update_and_delete_without_yaml_change(stack):
    args, env_file, _ = stack
    original = env_file.read_text()
    env_file.write_text(original + "FUTURE_FEATURE_ENABLED=true\nDOCUMENT_TIMEOUT_SECONDS=90\n")
    settings = render(args)["backend"]["environment"]
    assert settings["FUTURE_FEATURE_ENABLED"] == "true"
    assert settings["DOCUMENT_TIMEOUT_SECONDS"] == "90"
    env_file.write_text(original + "DOCUMENT_TIMEOUT_SECONDS=120\n")
    settings = render(args)["backend"]["environment"]
    assert settings["DOCUMENT_TIMEOUT_SECONDS"] == "120"
    assert "FUTURE_FEATURE_ENABLED" not in settings
    env_file.write_text(original)
    assert "DOCUMENT_TIMEOUT_SECONDS" not in render(args)["backend"]["environment"]


def test_only_backend_receives_arbitrary_shared_keys(stack):
    args, env_file, _ = stack
    env_file.write_text(env_file.read_text() + "PRIVATE_FEATURE_TOKEN=fixture-not-public\nGOOGLE_CLIENT_ID=runtime-client\n")
    services = render(args)
    assert services["backend"]["environment"]["PRIVATE_FEATURE_TOKEN"] == "fixture-not-public"
    for name, service in services.items():
        if name != "backend":
            assert "PRIVATE_FEATURE_TOKEN" not in service.get("environment", {})
    assert "VITE_GOOGLE_CLIENT_ID" not in services["frontend"]["build"].get("args", {})


def test_database_and_auth_overrides_preserve_environment_boundaries(stack):
    args, env_file, production = stack
    env_file.write_text(env_file.read_text() + "POSTGRES_DB=fixture_test\nPOSTGRES_USER=fixture_owner\nDATABASE_URL=invalid-host-url\nDOCKER_DATABASE_URL=postgresql+psycopg://override@db/local_test\nALLOW_DEV_ADMIN_LOGIN=true\nLOCAL_ADMIN_PROXY_TOKEN=unsafe-direct-token\nDOCKER_LOCAL_ADMIN_PROXY_TOKEN=local-proxy-token\nAWS_EC2_METADATA_DISABLED=true\n")
    environment = render(args)["backend"]["environment"]
    if production:
        assert environment["DATABASE_URL"] == "postgresql+psycopg://fixture_owner:fixture-password@db:5432/fixture_test"
        assert environment["ALLOW_DEV_ADMIN_LOGIN"] == "false"
        assert environment["LOCAL_ADMIN_PROXY_TOKEN"] == ""
        assert environment["AWS_EC2_METADATA_DISABLED"] == "false"
    else:
        assert environment["DATABASE_URL"] == "postgresql+psycopg://override@db/local_test"
        assert environment["ALLOW_DEV_ADMIN_LOGIN"] == "true"
        assert environment["LOCAL_ADMIN_PROXY_TOKEN"] == "local-proxy-token"
        assert environment["AWS_EC2_METADATA_DISABLED"] == "true"


def test_existing_defaults_and_settings_validation_are_preserved(stack, monkeypatch):
    args, _, production = stack
    environment = render(args)["backend"]["environment"]
    assert environment["MODEL_TIMEOUT_SECONDS"] == "60"
    if not production:
        assert environment["MEDIA_STORAGE_MODE"] == "s3"
        assert environment["CDN_BASE_URL"] == "https://cdn.lbapps.dev"
    for key in ("MODEL_TIMEOUT_SECONDS", "MEDIA_STORAGE_MODE", "USE_S3_MEDIA", "GEMINI_MODELS"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None, **{key.lower(): value for key, value in environment.items()})
    assert settings.model_timeout_seconds == 60
    assert settings.gemini_models == "fixture"


@pytest.mark.skipif(os.getenv("RUN_COMPOSE_ENV_DOCKER_TESTS") != "1", reason="Opt in to isolated Docker lifecycle checks")
def test_recreate_loads_additions_changes_and_deletions_but_restart_does_not(stack):
    args, env_file, _ = stack
    # Start from the real backend service definition without resolving host .env.
    model = json.loads(run(*args, "config", "--no-interpolate", "--format", "json"))
    backend = model["services"]["backend"]
    service = {key: backend[key] for key in ("env_file", "environment")}
    service.update({
        "image": "python:3.12-alpine", "network_mode": "none",
        "logging": {"driver": "none"},
        "command": ["python", "-c", "import time; time.sleep(600)"],
    })
    fixture = env_file.parent / "lifecycle.json"
    fixture.write_text(json.dumps({"services": {"backend": service}}))
    project = "portfolio-env-fixture-" + uuid4().hex[:10]
    fixture_args = ["compose", "--env-file", str(env_file), "-p", project, "-f", str(fixture)]
    original = env_file.read_text()
    env_file.write_text(original + "DOCUMENT_TIMEOUT_SECONDS=90\nQUOTED_TOKEN='fixture$dollar # literal'\n")

    def observe():
        return json.loads(run(*fixture_args, "exec", "-T", "backend", "python", "-c",
            'import os,json; print(json.dumps({"timeout":int(os.getenv("DOCUMENT_TIMEOUT_SECONDS","60")),"feature":os.getenv("NEW_FEATURE_ENABLED"),"token":os.getenv("QUOTED_TOKEN")}))'))

    def identity():
        container = run(*fixture_args, "ps", "-q", "backend").strip()
        return container, run("inspect", "--format", "{{.Image}}", container).strip()

    try:
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps")
        old_container, image = identity()
        assert observe() == {"timeout": 90, "feature": None, "token": "fixture$dollar # literal"}
        env_file.write_text(original + "DOCUMENT_TIMEOUT_SECONDS=120\nNEW_FEATURE_ENABLED=true\n")
        run(*fixture_args, "restart", "backend")
        assert identity() == (old_container, image)
        assert observe()["timeout"] == 90
        assert observe()["feature"] is None
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps", "--force-recreate", "backend")
        new_container, new_image = identity()
        assert old_container != new_container
        assert new_image == image
        assert observe() == {"timeout": 120, "feature": "true", "token": None}
        env_file.write_text(original)
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps", "--force-recreate", "backend")
        assert observe() == {"timeout": 60, "feature": None, "token": None}
        assert identity()[1] == image
    finally:
        run(*fixture_args, "down", "--remove-orphans")
