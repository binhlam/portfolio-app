"""Per-agent Gemini model order and per-model thinking levels."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors, types
from pydantic import ValidationError

from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter
from app.adapters.outbound.ai.resilient_gemini import PinnedGeminiLanguageModel
from app.config import Settings, parse_model_specs


@pytest.fixture(autouse=True)
def connection_components(monkeypatch):
    values = {
        "APP_ENV": "test", "DB_HOST": "127.0.0.1", "DB_PORT": "5432",
        "POSTGRES_USER": "fixture_user", "DB_PASSWORD": "fixture-password",
        "POSTGRES_DB": "fixture_test", "ALLOW_DEV_ADMIN_LOGIN": "false",
        "LOCAL_ADMIN_PROXY_TOKEN": "", "MIGRATION_DB_USER": "", "MIGRATION_DB_PASSWORD": "",
        "GEMINI_MODELS": "shared-flash,shared-standby",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    for key in ("VISITOR_GEMINI_MODELS", "ADMIN_GEMINI_MODELS"):
        monkeypatch.delenv(key, raising=False)


def test_parse_model_specs_reads_optional_thinking_levels():
    assert parse_model_specs(" lite , flash:LOW ,, pro:high ") == [("lite", None), ("flash", "low"), ("pro", "high")]


def test_agents_fall_back_to_the_shared_model_list():
    settings = Settings(_env_file=None)
    assert settings.visitor_model_specs == [("shared-flash", None), ("shared-standby", None)]
    assert settings.admin_model_specs == settings.visitor_model_specs


def test_each_agent_can_have_its_own_models(monkeypatch):
    monkeypatch.setenv("VISITOR_GEMINI_MODELS", "visitor-lite,visitor-flash:low")
    monkeypatch.setenv("ADMIN_GEMINI_MODELS", "admin-flash:medium")
    settings = Settings(_env_file=None)
    assert settings.visitor_model_specs == [("visitor-lite", None), ("visitor-flash", "low")]
    assert settings.admin_model_specs == [("admin-flash", "medium")]
    assert settings.gemini_model_list == ["shared-flash", "shared-standby"]


def test_shared_list_level_suffix_is_not_part_of_the_model_id(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "flash:low")
    assert Settings(_env_file=None).gemini_model_list == ["flash"]


@pytest.mark.parametrize("field", ["GEMINI_MODELS", "VISITOR_GEMINI_MODELS", "ADMIN_GEMINI_MODELS"])
def test_unknown_thinking_level_is_rejected(monkeypatch, field):
    monkeypatch.setenv(field, "flash:fastest")
    with pytest.raises(ValidationError, match="unknown thinking level 'fastest'"):
        Settings(_env_file=None)


def pinned(level):
    model = PinnedGeminiLanguageModel("", "pinned-model", 5, level)
    call = AsyncMock(return_value=types.GenerateContentResponse())
    model.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=call)))
    return model, call


async def test_thinking_level_is_sent_without_changing_the_callers_config():
    model, call = pinned("low")
    config = types.GenerateContentConfig(max_output_tokens=10)
    await model._generate([], config)
    sent = call.call_args.kwargs["config"]
    assert sent.thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert sent.max_output_tokens == 10
    assert config.thinking_config is None


async def test_no_level_keeps_the_model_default():
    model, call = pinned(None)
    await model._generate([], types.GenerateContentConfig())
    assert call.call_args.kwargs["config"].thinking_config is None


async def test_admin_fallback_uses_each_models_own_level():
    adapter = AdminAgentGeminiAdapter("", ["primary", "standby"], 5, {"primary": "medium", "standby": "low"})
    reply = types.GenerateContentResponse(candidates=[types.Candidate(
        content=types.Content(role="model", parts=[types.Part(text="Done")]))])
    call = AsyncMock(side_effect=[errors.ServerError(503, {"error": {"message": "busy"}})] * 2 + [reply])
    adapter.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=call)))
    turn = await adapter.react_step("command", [], [])
    assert turn.text == "Done"
    sent = [(c.kwargs["model"], c.kwargs["config"].thinking_config.thinking_level) for c in call.call_args_list]
    assert sent == [("primary", types.ThinkingLevel.MEDIUM)] * 2 + [("standby", types.ThinkingLevel.LOW)]
