import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.inbound.http import admin_session
from app.adapters.inbound.http.analytics_routes import router as analytics_router
from app.adapters.inbound.http.diagram_routes import create_diagram_router
from tests.admin_helpers import MemorySessions


@pytest.fixture
async def private_library(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<h1>Private diagram library</h1>")
    dated = tmp_path / "2026-10-09"
    dated.mkdir()
    (dated / "example.puml").write_text("@startuml\nAlice -> Bob\n@enduml")
    (dated / "manifest.json").write_text('[{"edit_url":"private-editor-url"}]')
    role = SimpleNamespace(value="admin")

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def scalar(self, statement):
            return SimpleNamespace(role=role.value) if role.value else None

    app = FastAPI()
    app.state.sessions = Session
    app.state.admin_session_store = MemorySessions()
    app.state.google_client_id = "configured-audience"
    app.include_router(analytics_router)
    app.include_router(create_diagram_router(tmp_path))
    verifier = Mock(return_value={"email": "admin@example.test", "email_verified": True})
    monkeypatch.setattr(admin_session.id_token, "verify_oauth2_token", verifier)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client, app, role, verifier


async def sign_in(client):
    return await client.post("/api/analytics/login", json={"credential": "valid-google-token"})


async def test_anonymous_and_legacy_tokens_cannot_read_library_or_sources(private_library):
    client, _, _, _ = private_library
    for headers in [
        {},
        {"Authorization": "Bearer ltp0374-admin-token"},
        {"Cookie": "portfolio_admin_session=forged"},
    ]:
        page = await client.get("/diagrams/index.html", headers=headers)
        assert page.status_code == 303
        assert page.headers["location"].startswith("/admin/login?returnTo=")
        assert "Private diagram library" not in page.text
        assert "no-store" in page.headers["cache-control"]
        for resource in ["2026-10-09/example.puml", "2026-10-09/manifest.json"]:
            assert (await client.get("/diagrams/" + resource, headers=headers)).status_code == 401


async def test_verified_admin_can_read_private_page_and_sources(private_library):
    client, _, _, verifier = private_library
    login = await sign_in(client)
    assert login.status_code == 200
    verifier.assert_called_once()
    assert verifier.call_args.args[0] == "valid-google-token"
    assert verifier.call_args.args[2] == "configured-audience"
    cookie = login.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Max-Age=28800" in cookie
    assert "ltp0374-admin-token" not in cookie
    assert (await client.get("/diagrams/index.html")).status_code == 200
    assert (await client.get("/diagrams/2026-10-09/example.puml")).text.startswith("@startuml")
    assert (await client.get("/diagrams/2026-10-09/manifest.json")).json()[0][
        "edit_url"
    ] == "private-editor-url"
    assert (await client.get("/diagrams/2026-10-09/index.html")).headers[
        "location"
    ] == "/diagrams/index.html"
    assert (await client.get("/diagrams/2026-10-09/no-file.puml")).status_code == 404
    assert (await client.get("/diagrams/2026-10-09/%2e%2e/%2e%2e/secret.puml")).status_code == 404
    assert (await client.get("/diagrams/index.html.puml")).status_code == 404


@pytest.mark.parametrize("role_value", ["user", None])
async def test_non_admin_cannot_start_session(private_library, role_value):
    client, _, role, _ = private_library
    role.value = role_value
    response = await sign_in(client)
    assert response.status_code == 403
    assert admin_session.COOKIE_NAME not in client.cookies


async def test_email_only_invalid_token_and_unverified_email_are_denied(private_library):
    client, _, _, verifier = private_library
    assert (
        await client.post("/api/analytics/login", json={"email": "admin@example.test"})
    ).status_code == 401
    verifier.assert_not_called()
    verifier.side_effect = ValueError("bad signature / expiry / audience")
    assert (await sign_in(client)).status_code == 401
    verifier.side_effect = None
    verifier.return_value = {"email": "admin@example.test", "email_verified": False}
    assert (await sign_in(client)).status_code == 401


async def test_role_revocation_expiry_and_logout_revoke_access(private_library):
    client, app, role, _ = private_library
    await sign_in(client)
    role.value = "user"
    assert (await client.get("/diagrams/2026-10-09/example.puml")).status_code == 403
    role.value = "admin"
    await sign_in(client)
    token = client.cookies.get(admin_session.COOKIE_NAME)
    email, _ = app.state.admin_session_store.entries[token]
    app.state.admin_session_store.entries[token] = (email, time.time() - 1)
    assert (await client.get("/diagrams/2026-10-09/example.puml")).status_code == 401
    await sign_in(client)
    token = client.cookies.get(admin_session.COOKIE_NAME)
    assert (await client.post("/api/analytics/logout")).status_code == 200
    assert token not in app.state.admin_session_store.entries
    assert (await client.get("/diagrams/index.html")).status_code == 303


async def test_missing_google_audience_fails_closed(private_library):
    client, app, _, _ = private_library
    app.state.google_client_id = ""
    assert (await sign_in(client)).status_code == 503


async def test_login_options_expose_only_public_runtime_settings(private_library):
    client, app, _, _ = private_library
    app.state.anthropic_api_key = "fixture-secret-never-public"
    response = await client.get("/api/analytics/login-options")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"dev_login": False, "google_client_id": "configured-audience"}
    app.state.google_client_id = "updated-audience"
    assert (await client.get("/api/analytics/login-options")).json()["google_client_id"] == "updated-audience"
    assert "fixture-secret" not in response.text
