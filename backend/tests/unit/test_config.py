import pytest
from pydantic import ValidationError

from app.config import Settings


def test_model_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "  gemini-test-flash  ")
    assert Settings(_env_file=None).gemini_models == "gemini-test-flash"


def test_process_environment_overrides_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / "model.env"
    env_file.write_text("GEMINI_MODELS=file-model\n")
    monkeypatch.setenv("GEMINI_MODELS", "process-model")
    assert Settings(_env_file=env_file).gemini_models == "process-model"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_blank_model_is_rejected(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GEMINI_MODELS", raising=False)
    else:
        monkeypatch.setenv("GEMINI_MODELS", value)
    with pytest.raises(ValidationError) as captured:
        Settings(_env_file=None)
    assert captured.value.errors()[0]["loc"] == ("gemini_models",)
