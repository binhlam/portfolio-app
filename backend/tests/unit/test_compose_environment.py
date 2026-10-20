"""Single-file Compose contract; all values are disposable fixtures, never host .env.

RUN_COMPOSE_ENV_DOCKER_TESTS=1 also checks a real network-isolated container lifecycle.
No Portfolio container, application volume or AWS service is used.
"""

import json
import os
import re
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
    template = (ROOT / ".env.example").read_text()
    env_file.write_text(template.replace("your-enabled-model-id", "fixture"))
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


def test_no_backend_overrides_and_explicit_values_are_the_source_of_truth(stack):
    args, env_file, _ = stack
    raw = json.loads(run(*args, "config", "--no-interpolate", "--format", "json"))
    assert not raw["services"]["backend"].get("environment")
    env_file.write_text(env_file.read_text() + "\nMODEL_TIMEOUT_SECONDS=77\nDB_HOST=custom-db\nDB_PORT=5544\nAWS_EC2_METADATA_DISABLED=false\n")
    environment = render(args)["backend"]["environment"]
    assert environment["MODEL_TIMEOUT_SECONDS"] == "77"
    assert environment["DB_HOST"] == "custom-db"
    assert environment["DB_PORT"] == "5544"
    assert environment["AWS_EC2_METADATA_DISABLED"] == "false"
    settings = Settings(_env_file=None, **{key.lower(): value for key, value in environment.items()})
    assert settings.model_timeout_seconds == 77
    assert settings.db_host == "custom-db"
    assert settings.db_port == 5544


def test_deleting_a_value_does_not_restore_a_yaml_default(stack):
    args, env_file, _ = stack
    env_file.write_text("\n".join(line for line in env_file.read_text().splitlines() if not line.startswith("MODEL_TIMEOUT_SECONDS=")) + "\n")
    assert "MODEL_TIMEOUT_SECONDS" not in render(args)["backend"]["environment"]


@pytest.mark.skipif(os.getenv("RUN_COMPOSE_ENV_DOCKER_TESTS") != "1", reason="Opt in to isolated Docker lifecycle checks")
def test_recreate_loads_additions_changes_and_deletions_but_restart_does_not(stack):
    args, env_file, _ = stack
    # Start from the real backend service definition without resolving host .env.
    model = json.loads(run(*args, "config", "--no-interpolate", "--format", "json"))
    backend = model["services"]["backend"]
    service = {"env_file": backend["env_file"]}
    service.update({
        "image": "portfolio-backend:latest", "network_mode": "none",
        "volumes": [str(ROOT / "backend/app/config.py") + ":/app/app/config.py:ro"],
        "stop_grace_period": "1s",
        "logging": {"driver": "none"},
        "command": ["python", "-c", "import signal,time; signal.signal(signal.SIGTERM, lambda *_: exit(0)); time.sleep(600)"],
    })
    fixture = env_file.parent / "lifecycle.json"
    fixture.write_text(json.dumps({"services": {"backend": service}}))
    project = "portfolio-env-fixture-" + uuid4().hex[:10]
    fixture_args = ["compose", "--env-file", str(env_file), "-p", project, "-f", str(fixture)]
    original = env_file.read_text()
    env_file.write_text(original + "DOCUMENT_TIMEOUT_SECONDS=90\nQUOTED_TOKEN='fixture$dollar # literal'\n")

    def observe():
        return json.loads(run(*fixture_args, "exec", "-T", "backend", "python", "-c",
            'import os,json; from app.config import Settings; from sqlalchemy.engine import make_url; s=Settings(_env_file=None); u=make_url(s.database_url.get_secret_value()); print(json.dumps({"timeout":int(os.getenv("DOCUMENT_TIMEOUT_SECONDS","60")),"feature":os.getenv("NEW_FEATURE_ENABLED"),"token":os.getenv("QUOTED_TOKEN"),"db_host":u.host,"db_user":u.username}))'))

    def identity():
        container = run(*fixture_args, "ps", "-q", "backend").strip()
        return container, run("inspect", "--format", "{{.Image}}", container).strip()

    try:
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps")
        old_container, image = identity()
        assert observe() == {"timeout": 90, "feature": None, "token": "fixture$dollar # literal", "db_host": "db", "db_user": "portfolio_owner"}
        env_file.write_text(original + "DOCUMENT_TIMEOUT_SECONDS=120\nNEW_FEATURE_ENABLED=true\n")
        run(*fixture_args, "restart", "backend")
        assert identity() == (old_container, image)
        assert observe()["timeout"] == 90
        assert observe()["feature"] is None
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps", "--force-recreate", "backend")
        new_container, new_image = identity()
        assert old_container != new_container
        assert new_image == image
        assert observe() == {"timeout": 120, "feature": "true", "token": None, "db_host": "db", "db_user": "portfolio_owner"}
        env_file.write_text(original)
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never", "--no-deps", "--force-recreate", "backend")
        assert observe() == {"timeout": 60, "feature": None, "token": None, "db_host": "db", "db_user": "portfolio_owner"}
        assert identity()[1] == image
    finally:
        run(*fixture_args, "down", "--remove-orphans")


@pytest.mark.skipif(os.getenv("RUN_COMPOSE_ENV_DOCKER_TESTS") != "1", reason="Opt in to isolated Docker connection checks")
def test_python_database_connection_and_exporter_accept_special_password(stack):
    import time
    import urllib.error
    import urllib.request

    args, env_file, _ = stack
    env_file.write_text("\n".join(
        "DB_PASSWORD='fixture:@/$ #?%'" if line.startswith("DB_PASSWORD=") else
        "POSTGRES_DB=configuration_test" if line.startswith("POSTGRES_DB=") else line
        for line in env_file.read_text().splitlines()
    ) + "\n")
    raw = json.loads(run(*args, "config", "--no-interpolate", "--format", "json"))["services"]
    database = {key: raw["db"][key] for key in ("image", "environment")}
    database.update({"tmpfs": ["/var/lib/postgresql/data"], "logging": {"driver": "none"}, "stop_grace_period": "1s"})
    backend = {
        "image": "portfolio-backend:latest", "env_file": raw["backend"]["env_file"],
        "volumes": [str(ROOT / "backend/app/config.py") + ":/app/app/config.py:ro"],
        "logging": {"driver": "none"}, "stop_grace_period": "1s",
        "command": ["python", "-c", "import signal,time; signal.signal(signal.SIGTERM, lambda *_: exit(0)); time.sleep(600)"],
    }
    exporter = {key: raw["postgres-exporter"][key] for key in ("image", "environment")}
    exporter.update({"ports": ["127.0.0.1::9187"], "logging": {"driver": "json-file", "options": {"max-size": "32k"}}, "stop_grace_period": "1s"})
    fixture = env_file.parent / "connection.json"
    fixture.write_text(json.dumps({"services": {"db": database, "backend": backend, "postgres-exporter": exporter}}))
    fixture_args = ["compose", "--env-file", str(env_file), "-p", "portfolio-connection-fixture-" + uuid4().hex[:10], "-f", str(fixture)]
    try:
        run(*fixture_args, "up", "-d", "--no-build", "--pull", "never")
        deadline = time.monotonic() + 30
        while True:
            # pg_isready can return nonzero during startup; inspect it without failing early.
            check = subprocess.run([DOCKER, *fixture_args, "exec", "-T", "db", "pg_isready", "-U", "portfolio_owner", "-d", "configuration_test"], capture_output=True)
            if check.returncode == 0:
                break
            assert time.monotonic() < deadline, "Disposable PostgreSQL did not start"
            time.sleep(0.3)
        code = 'from app.config import Settings; from sqlalchemy import create_engine,text; e=create_engine(Settings(_env_file=None).database_url.get_secret_value()); c=e.connect(); assert c.scalar(text("select 1"))==1; c.close(); e.dispose(); print("connected")'
        assert run(*fixture_args, "exec", "-T", "backend", "python", "-c", code).strip() == "connected"
        port = run(*fixture_args, "port", "postgres-exporter", "9187").strip().rsplit(":", 1)[-1]
        deadline = time.monotonic() + 30
        metrics = ""
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:" + port + "/metrics", timeout=3) as response:
                    metrics = response.read().decode()
                if any(re.fullmatch(r'pg_up(?:\{[^}]*\})? 1(?:\.0)?', line) for line in metrics.splitlines()):
                    break
            except (urllib.error.URLError, TimeoutError):
                pass
            if time.monotonic() >= deadline:
                container = run(*fixture_args, "ps", "-q", "postgres-exporter").strip()
                logs = subprocess.run([DOCKER, "logs", "--tail", "10", container], capture_output=True, text=True)
                pytest.fail("Fixture exporter connection failed: " + (logs.stdout + logs.stderr)[-2400:])
            time.sleep(0.3)
    finally:
        run(*fixture_args, "down", "--remove-orphans")


@pytest.mark.skipif(os.getenv("RUN_COMPOSE_ENV_DOCKER_TESTS") != "1", reason="Opt in to isolated Nginx entrypoint checks")
@pytest.mark.parametrize("token", ["", "a" * 64, "invalid-fixture-token"])
def test_nginx_entrypoint_reads_only_the_canonical_proxy_token(token):
    command = [DOCKER, "run", "--rm", "--pull", "never", "--network", "none", "--entrypoint", "sh",
        "-e", "LOCAL_ADMIN_PROXY_TOKEN=" + token,
        "-v", str(ROOT / "frontend/docker-entrypoint-local-admin.sh") + ":/tmp/check-entrypoint.sh:ro",
        "portfolio-frontend:latest", "-c", "sh /tmp/check-entrypoint.sh && cat /etc/nginx/snippets/local-admin-proxy.conf"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    if token == "invalid-fixture-token":
        assert result.returncode != 0
        assert token not in result.stdout + result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == f'proxy_set_header X-Portfolio-Local-Proxy "{token}";'
