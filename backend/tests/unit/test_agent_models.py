"""Per-agent Claude model order and per-model effort levels."""

import pytest
from pydantic import ValidationError

from app.adapters.outbound.ai.claude import ClaudeAdminAgentModel
from app.config import Settings, parse_model_specs
from tests.unit.test_claude_adapter import busy, client_with, message, text


@pytest.fixture(autouse=True)
def connection_components(monkeypatch):
    values = {
        "APP_ENV": "test", "DB_HOST": "127.0.0.1", "DB_PORT": "5432",
        "POSTGRES_USER": "fixture_user", "DB_PASSWORD": "fixture-password",
        "POSTGRES_DB": "fixture_test", "ALLOW_DEV_ADMIN_LOGIN": "false",
        "LOCAL_ADMIN_PROXY_TOKEN": "", "MIGRATION_DB_USER": "", "MIGRATION_DB_PASSWORD": "",
        "ANTHROPIC_MODELS": "shared-primary,shared-standby",
        "VISITOR_ANTHROPIC_MODELS": "", "ADMIN_ANTHROPIC_MODELS": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_parse_model_specs_reads_optional_effort_levels():
    assert parse_model_specs(" haiku , sonnet:LOW ,, opus:xhigh ") == [("haiku", None), ("sonnet", "low"), ("opus", "xhigh")]


def test_agents_fall_back_to_the_shared_model_list():
    settings = Settings(_env_file=None)
    assert settings.visitor_model_specs == [("shared-primary", None), ("shared-standby", None)]
    assert settings.admin_model_specs == settings.visitor_model_specs


def test_defaults_match_each_agents_tier(monkeypatch):
    for key in ("ANTHROPIC_MODELS", "VISITOR_ANTHROPIC_MODELS", "ADMIN_ANTHROPIC_MODELS"):
        monkeypatch.delenv(key)
    settings = Settings(_env_file=None)
    assert settings.visitor_model_specs == [("claude-sonnet-5-5", "low"), ("claude-haiku-5-5", None)]
    assert settings.admin_model_specs == [("claude-sonnet-5-5", None), ("claude-sonnet-5", None)]
    assert settings.anthropic_model_specs == settings.admin_model_specs


def test_each_agent_can_have_its_own_models(monkeypatch):
    monkeypatch.setenv("VISITOR_ANTHROPIC_MODELS", "visitor-haiku,visitor-sonnet:low")
    monkeypatch.setenv("ADMIN_ANTHROPIC_MODELS", "admin-sonnet:medium")
    settings = Settings(_env_file=None)
    assert settings.visitor_model_specs == [("visitor-haiku", None), ("visitor-sonnet", "low")]
    assert settings.admin_model_specs == [("admin-sonnet", "medium")]
    assert settings.anthropic_model_specs == [("shared-primary", None), ("shared-standby", None)]


@pytest.mark.parametrize("field", ["ANTHROPIC_MODELS", "VISITOR_ANTHROPIC_MODELS", "ADMIN_ANTHROPIC_MODELS"])
def test_unknown_effort_level_is_rejected(monkeypatch, field):
    monkeypatch.setenv(field, "sonnet:fastest")
    with pytest.raises(ValidationError, match="unknown effort level 'fastest'"):
        Settings(_env_file=None)


async def test_admin_fallback_uses_each_models_own_effort(no_retry_pause):
    client, fake = client_with(*busy(), message(text("Done")))
    model = ClaudeAdminAgentModel(client, [("primary", "high"), ("standby", None)])
    turn = await model.react_step("command", [], [], role="researcher")
    assert turn.text == "Done"
    sent = [(r["model"], r["output_config"]["effort"]) for r in fake.requests]
    # A configured level wins; without one the role's default (researcher: low) applies.
    assert sent == [("primary", "high")] * 2 + [("standby", "low")]
