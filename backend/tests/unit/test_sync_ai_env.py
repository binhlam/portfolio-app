"""The host script that rewrites the AI settings of the production env file on every deployment."""

import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / ".github" / "scripts" / "sync-ai-env.sh"
OTHER = "APP_ENV=production\nDB_PASSWORD=fixture-db\n# GEMINI is only mentioned in this comment\n"


def run(env_file: Path, stdin: str):
    return subprocess.run(["bash", str(SCRIPT), str(env_file)], input=stdin, capture_output=True, text=True)


@pytest.fixture
def env_file(tmp_path):
    path = tmp_path / ".env"
    path.write_text(
        OTHER
        + "AI_PROVIDER=gemini\nGEMINI_API_KEY=old-fixture\nGEMINI_MODEL=a\nexport GEMINI_MODELS=a,b\n"
        + "VISITOR_GEMINI_MODELS=c\nANTHROPIC_MODEL=claude-old\n"
    )
    path.chmod(0o640)
    return path


def test_key_from_stdin_replaces_the_ai_settings_and_keeps_everything_else(env_file):
    result = run(env_file, "fixture-key")
    assert result.returncode == 0
    assert env_file.read_text() == OTHER + "AI_PROVIDER=anthropic\nANTHROPIC_API_KEY=fixture-key\n"
    assert "fixture-key" not in result.stdout + result.stderr
    assert stat.S_IMODE(env_file.stat().st_mode) in (0o640, 0o600)
    assert [p.name for p in env_file.parent.iterdir()] == [".env"]


def test_empty_stdin_keeps_the_key_already_in_the_file(env_file):
    env_file.write_text(env_file.read_text() + "ANTHROPIC_API_KEY=host-key\n")
    result = run(env_file, "")
    assert result.returncode == 0
    assert env_file.read_text() == OTHER + "AI_PROVIDER=anthropic\nANTHROPIC_API_KEY=host-key\n"


def test_without_any_key_the_file_is_untouched_and_the_script_fails(env_file):
    before = env_file.read_text()
    result = run(env_file, "")
    assert result.returncode == 1 and "no Claude key" in result.stderr
    assert env_file.read_text() == before
    assert [p.name for p in env_file.parent.iterdir()] == [".env"]


def test_a_missing_file_fails(tmp_path):
    assert run(tmp_path / "absent", "fixture-key").returncode == 1
