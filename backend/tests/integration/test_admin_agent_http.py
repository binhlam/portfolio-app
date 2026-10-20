"""Real PostgreSQL + real FastMCP transport; only the language model/AWS are fixtures.

Requires a disposable, migrated PORTFOLIO_TEST_DATABASE_URL ending in _test.
Never reads Settings' default database or the user's Gemini key.
"""

import asyncio
import io
import os
import time
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.inbound.http import admin_session
from app.adapters.outbound.persistence.admin_workspace import PostgresAdminWorkspaceStore
from app.adapters.outbound.persistence.models import (
    AboutProfile,
    AdminDashboardRecord,
    AdminProposalRecord,
    ProjectRecord,
    User,
)
from app.application.ports.admin_agent import AdminAgentModelTurn, AdminAgentToolCall
from app.application.ports.chat import ModelUnavailable
from app.bootstrap import create_app
from app.config import Settings
from tests.admin_helpers import database_settings

URL = os.getenv("PORTFOLIO_TEST_DATABASE_URL", "")
pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not URL, reason="Set a disposable PORTFOLIO_TEST_DATABASE_URL"),
]


def call(name, **arguments):
    return AdminAgentToolCall(str(uuid4()), name, arguments)


class ScriptedModel:
    def __init__(self):
        self.turns = []
        self.commands = []
        self.tools = []

    async def react_step(self, command, history, tools):
        self.commands.append(command)
        self.tools = tools
        if not self.turns:
            return AdminAgentModelTurn("", (), "Draft ready for review.")
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return AdminAgentModelTurn("", tuple(turn), "")


def project_values(id="alpha", archive=False, order=0):
    return dict(
        id=id,
        title=id.title(),
        summary="Original summary",
        year="2024",
        context="Academic team project",
        project_type="Academic project",
        technologies=["Python"],
        thumbnail="",
        contributions=["Implemented API"],
        sections=[{"heading": "Original", "paragraphs": ["Original article"]}],
        evidence=[{"label": "Source", "detail": "User supplied"}],
        limitations=["Prototype"],
        status="published",
        body_html="<h2>Original</h2><p>Original article</p>",
        archive=archive,
        display_order=order,
        revision=1,
    )


@pytest.fixture
async def system(monkeypatch):
    assert URL.split("?")[0].endswith("_test"), "Refuse to reset a non-test database"
    engine = create_async_engine(URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as session, session.begin():
        await session.execute(
            text(
                "TRUNCATE admin_effects, admin_proposals, admin_conversations, admin_sessions, admin_dashboards, page_views, projects, about_profile, users RESTART IDENTITY"
            )
        )
        session.add_all(
            [
                ProjectRecord(**project_values("alpha", order=0)),
                ProjectRecord(**project_values("hidden", True, 1)),
                ProjectRecord(**project_values("beta", order=2)),
            ]
        )
        professional = project_values("professional")
        professional["project_type"] = "Professional project"
        session.add(ProjectRecord(**professional))
        session.add(
            AboutProfile(
                id="main",
                name="Thai Binh Lam",
                title="Engineer",
                body=["Original profile"],
                experience=[{"company": "Existing"}],
                education=[],
                tech_stack=[],
                revision=1,
            )
        )
        session.add(User(username="Admin", email="admin@example.test", role="admin"))
        session.add(
            AdminDashboardRecord(
                id="access",
                title="Access Dashboard",
                description="Existing dashboard",
                path_filter="",
                widgets=[
                    {
                        "id": "views",
                        "title": "Views",
                        "metric": "total_views",
                        "chart": "stat",
                        "width": "half",
                    }
                ],
                revision=1,
            )
        )
    settings = Settings(
        _env_file=None,
        **database_settings(URL),
        gemini_models="fixture",
        gemini_api_key="",
        google_client_id="fixture-client",
    )
    app = create_app(settings)
    model = ScriptedModel()
    app.state.admin_agent.model = model
    monkeypatch.setattr(
        admin_session.id_token,
        "verify_oauth2_token",
        lambda *a: {"email": "admin@example.test", "email_verified": True},
    )
    ready = asyncio.Event()
    stop = asyncio.Event()

    async def lifespan_task():
        async with app.router.lifespan_context(app):
            ready.set()
            await stop.wait()

    lifecycle = asyncio.create_task(lifespan_task())
    await ready.wait()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            login = await client.post("/api/analytics/login", json={"credential": "fixture"})
            assert login.status_code == 200
            yield client, app, model, sessions, settings
    finally:
        stop.set()
        await lifecycle

    await engine.dispose()


async def prepare(system, calls, previous=None, command="Requested change"):
    client, app, model, *_ = system
    model.turns = [calls, []]
    response = await client.post(
        "/api/admin/agent/chat",
        json={
            "command": command,
            "conversation_id": previous["conversation_id"] if previous else str(uuid4()),
            "proposal_id": previous["id"] if previous else None,
            "revision": previous["revision"] if previous else None,
            "page": "/admin/projects",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


async def decide(client, p, approve=True, key=None):
    return await client.post(
        f"/api/admin/agent/proposals/{p['id']}/" + ("approve" if approve else "reject"),
        json={
            "revision": p["revision"],
            "digest": p["digest"],
            "idempotency_key": key or str(uuid4()),
        },
    )


async def test_refine_twice_then_approve_exact_revision_and_idempotent_replay(system):
    client, app, model, *_ = system
    original = await app.state.admin_store.read("project", "alpha")
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "First draft"})]
        )
    )["proposal"]
    assert await app.state.admin_store.read("project", "alpha") == original
    second = (
        await prepare(
            system,
            [call("update_project", project_id="alpha", changes={"summary": "Revised summary"})],
            p,
            "Please revise the summary",
        )
    )["proposal"]
    final = (
        await prepare(
            system,
            [
                call(
                    "update_project",
                    project_id="alpha",
                    changes={
                        "title": "Final title",
                        "body_html": "<h2>Work</h2><p>Final article</p><script>alert(1)</script><img src=x onerror=alert(1)>",
                    },
                )
            ],
            second,
            "Refine the title and article",
        )
    )["proposal"]
    assert final["revision"] > second["revision"] > p["revision"]
    assert "First draft" in model.commands[-1] and "Revised summary" in model.commands[-1]
    assert (await decide(client, p)).status_code == 409
    assert await app.state.admin_store.read("project", "alpha") == original
    key = str(uuid4())
    approved = await decide(client, final, key=key)
    assert approved.status_code == 200, approved.text
    saved = await app.state.admin_store.read("project", "alpha")
    assert saved["title"] == "Final title" and saved["summary"] == "Revised summary"
    assert (
        saved["contributions"] == original["contributions"]
        and saved["limitations"] == original["limitations"]
        and saved["year"] == "2024"
    )
    assert "<script" not in saved["body_html"] and "onerror" not in saved["body_html"]
    assert any(
        "Final article" in paragraph
        for section in saved["sections"]
        for paragraph in section["paragraphs"]
    )
    assert (await decide(client, final, key=key)).status_code == 200
    assert (await app.state.admin_store.read("project", "alpha"))["revision"] == saved["revision"]
    assert (await decide(client, final, False)).status_code == 409


async def test_reject_changes_no_live_data_and_never_executes(system):
    client, app, *_ = system
    before = await app.state.admin_store.read("project")
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"archive": True})]
        )
    )["proposal"]
    assert (await decide(client, p, False)).status_code == 200
    assert await app.state.admin_store.read("project") == before
    assert (await decide(client, p)).status_code == 409


async def test_profile_navigation_refinement_and_dashboard_create_edit(system):
    client, app, *_ = system
    response = await prepare(
        system,
        [
            call("navigate_admin_page", page="profile"),
            call("update_account_profile", changes={"title": "Software engineer"}),
        ],
    )
    assert response["navigate_to"] == "/admin/profile"
    p = response["proposal"]
    dashboard = {
        "title": "New dashboard",
        "description": "My overview",
        "widgets": [
            {
                "id": "trend",
                "title": "Daily trend",
                "metric": "daily_views",
                "chart": "line",
                "width": "full",
            }
        ],
        "path_filter": "/projects/alpha",
    }
    p = (
        await prepare(
            system, [call("create_dashboard", dashboard_id="overview", dashboard=dashboard)], p
        )
    )["proposal"]
    dashboard["title"] = "Final dashboard"
    p = (
        await prepare(
            system,
            [
                call("update_dashboard", dashboard_id="overview", dashboard=dashboard),
                call("update_account_profile", changes={"phone": "12345"}),
            ],
            p,
        )
    )["proposal"]
    assert (await app.state.admin_store.read("profile", "main"))["title"] == "Engineer"
    assert await app.state.admin_store.read("dashboard", "overview") is None
    assert (await decide(client, p)).status_code == 200
    profile = await app.state.admin_store.read("profile", "main")
    assert (
        profile["title"] == "Software engineer"
        and profile["phone"] == "12345"
        and profile["experience"] == [{"company": "Existing"}]
    )
    assert (await client.get("/api/admin/dashboards")).json()[1]["title"] == "Final dashboard"


async def test_manual_field_edit_creates_new_review_revision(system):
    client, app, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Draft"})]
        )
    )["proposal"]
    response = await client.patch(
        f"/api/admin/agent/proposals/{p['id']}",
        json={
            "conversation_id": p["conversation_id"],
            "revision": p["revision"],
            "resource": "project",
            "target": "alpha",
            "changes": {"title": "Edited in wizard"},
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["revision"] > p["revision"]
    assert (await decide(client, p)).status_code == 409
    assert (await decide(client, updated)).status_code == 200
    assert (await app.state.admin_store.read("project", "alpha"))["title"] == "Edited in wizard"


async def test_reorder_preserves_archived_slot_and_requires_current_category(system):
    client, app, *_ = system
    p = (
        await prepare(
            system,
            [call("reorder_projects", category="Academic project", project_ids=["beta", "alpha"])],
        )
    )["proposal"]
    assert p["operations"][0]["after"]["ids"] == ["beta", "hidden", "alpha"]
    assert (await decide(client, p)).status_code == 200
    assert (await app.state.admin_store.read("project_order", "Academic project"))["ids"] == [
        "beta",
        "hidden",
        "alpha",
    ]


async def test_atomic_batch_conflict_leaves_every_target_unchanged(system):
    client, app, _, sessions, *_ = system
    p = (
        await prepare(
            system,
            [
                call("update_project", project_id="alpha", changes={"title": "Candidate"}),
                call("update_account_profile", changes={"name": "New name"}),
            ],
        )
    )["proposal"]
    async with sessions() as s, s.begin():
        profile = await s.get(AboutProfile, "main")
        profile.title = "Concurrent edit"
        profile.revision += 1
    assert (await decide(client, p)).status_code == 409
    assert (await app.state.admin_store.read("project", "alpha"))["title"] == "Alpha"
    assert (await app.state.admin_store.read("profile", "main"))["name"] == "Thai Binh Lam"


async def test_expiry_owner_mismatch_digest_and_approve_during_refinement(system):
    client, app, _, sessions, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"archive": True})]
        )
    )["proposal"]
    bad = {**p, "digest": "0" * 64}
    assert (await decide(client, bad)).status_code == 409
    other = PostgresAdminWorkspaceStore(sessions)
    from app.application.ports.admin_workspace import ProposalNotFound

    with pytest.raises(ProposalNotFound):
        await other.get("other@example.test", p["id"])
    lease = await other.begin("admin@example.test", p["conversation_id"], p["id"], p["revision"])
    assert (await decide(client, p)).status_code == 409
    p = await other.finish("admin@example.test", lease, p["operations"], [])
    async with sessions() as s, s.begin():
        record = await s.get(AdminProposalRecord, p["id"])
        record.expires_at = int(time.time()) - 1
    assert (await decide(client, p)).status_code == 409
    assert (await client.get("/api/admin/agent/proposals/" + p["id"])).json()["status"] == "expired"


async def test_concurrent_approvals_execute_once(system):
    client, app, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Once"})]
        )
    )["proposal"]
    results = await asyncio.gather(decide(client, p), decide(client, p))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert (await app.state.admin_store.read("project", "alpha"))["revision"] == 2


async def test_two_workers_share_session_and_proposal(system):
    client, app, _, _, settings = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Worker B"})]
        )
    )["proposal"]
    app2 = create_app(settings)
    async with app2.router.lifespan_context(app2):
        async with AsyncClient(
            transport=ASGITransport(app=app2), base_url="http://testserver", cookies=client.cookies
        ) as other:
            assert (await other.get("/api/analytics/session")).status_code == 200
            assert (await other.get("/api/admin/agent/proposals/" + p["id"])).json()[
                "revision"
            ] == p["revision"]
            assert (await decide(other, p)).status_code == 200
    assert (await app.state.admin_store.read("project", "alpha"))["title"] == "Worker B"


@pytest.mark.parametrize(
    "bad_call",
    [
        call("update_project", project_id="alpha", changes={"project_type": "Invalid"}),
        call("update_project", project_id="alpha", changes={"title": "Allowed"}, approved=True),
        call("navigate_admin_page", page="https://evil.test"),
        call("update_account_profile", changes={"role": "admin"}),
    ],
)
async def test_actual_mcp_schema_rejects_invalid_or_privilege_arguments(system, bad_call):
    client, app, model, *_ = system
    before = await app.state.admin_store.read("project")
    model.turns = [[bad_call]]
    result = await client.post(
        "/api/admin/agent/chat", json={"command": "invalid", "conversation_id": str(uuid4())}
    )
    assert result.status_code == 503, result.text
    assert result.json()["detail"]["proposal"]["operations"] == []
    assert await app.state.admin_store.read("project") == before


async def test_create_is_insert_only_and_publication_is_explicit(system):
    client, app, model, *_ = system
    new = {
        k: v
        for k, v in project_values("new-item").items()
        if k not in {"revision", "display_order", "status"}
    }
    p = (await prepare(system, [call("create_project", project=new)]))["proposal"]
    assert p["operations"][0]["after"]["status"] == "draft"
    assert await app.state.admin_store.read("project", "new-item") is None
    assert (await decide(client, p)).status_code == 200
    model.turns = [[call("create_project", project=new)]]
    result = await client.post(
        "/api/admin/agent/chat",
        json={"command": "create duplicate", "conversation_id": str(uuid4())},
    )
    assert result.status_code == 503
    assert (await app.state.admin_store.read("project", "new-item"))["revision"] == 1


async def test_provider_failure_and_iteration_limit_preserve_prior_review(system):
    client, app, model, *_ = system
    p = (
        await prepare(
            system,
            [call("update_project", project_id="alpha", changes={"title": "Keep this draft"})],
        )
    )["proposal"]
    model.turns = [ModelUnavailable("quota_exceeded", "Quota exhausted")]
    r = await client.post(
        "/api/admin/agent/chat",
        json={
            "command": "revise",
            "conversation_id": p["conversation_id"],
            "proposal_id": p["id"],
            "revision": p["revision"],
        },
    )
    assert r.status_code == 503 and r.json()["detail"]["code"] == "quota_exceeded"
    assert r.json()["detail"]["proposal"]["operations"] == p["operations"]
    model.turns = [[call("get_project", project_id="alpha")]] * 8
    r = await client.post(
        "/api/admin/agent/chat", json={"command": "loop", "conversation_id": str(uuid4())}
    )
    assert r.status_code == 503 and "step limit" in r.text


async def test_chat_approval_text_has_no_execution_capability(system):
    client, app, model, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Not yet"})]
        )
    )["proposal"]
    before = await app.state.admin_store.read("project", "alpha")
    model.turns = [[]]
    r = await client.post(
        "/api/admin/agent/chat",
        json={
            "command": "approve now",
            "conversation_id": p["conversation_id"],
            "proposal_id": p["id"],
            "revision": p["revision"],
        },
    )
    assert r.status_code == 200
    assert not any("approve" in t["name"] or "execute" in t["name"] for t in model.tools)
    assert await app.state.admin_store.read("project", "alpha") == before
    assert (
        await client.post("/api/admin/agent/approve-draft", json={"project_id": "alpha"})
    ).status_code == 410


async def test_notifications_wait_for_approval_and_ambiguous_failure_is_not_retried(system):
    client, app, *_ = system
    send = AsyncMock(side_effect=TimeoutError("after remote accept"))
    app.state.admin_dispatcher.alerts.send_alert = send
    p = (
        await prepare(
            system,
            [call("send_admin_alert", subject="Requested alert", message="Requested message")],
        )
    )["proposal"]
    send.assert_not_awaited()
    key = str(uuid4())
    response = await decide(client, p, key=key)
    assert response.status_code == 200, response.text
    assert response.json()["effects"][0]["status"] == "unknown"
    assert (await decide(client, p, key=key)).status_code == 200
    send.assert_awaited_once()


async def test_image_upload_pins_bytes_and_has_no_write_before_approval(system, tmp_path):
    from PIL import Image

    client, app, model, *_ = system
    app.state.admin_dispatcher.media.local_upload_dir = tmp_path
    image = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(image, format="PNG")
    model.turns = [[call("prepare_media_upload")], []]
    response = await client.post(
        "/api/admin/agent/chat-upload",
        data={
            "payload": __import__("json").dumps(
                {"command": "upload this image", "conversation_id": str(uuid4())}
            )
        },
        files={"file": ("diagram.png", image.getvalue(), "image/png")},
    )
    assert response.status_code == 200, response.text
    p = response.json()["proposal"]
    assert list(tmp_path.iterdir()) == []
    assert (await decide(client, p)).json()["effects"][0]["status"] == "uploaded"
    files = list(tmp_path.iterdir())
    assert len(files) == 1 and files[0].read_bytes() == image.getvalue()


async def test_all_admin_paths_reject_anonymous_fixed_tokens_and_dev_bypass(system):
    client, app, *_ = system
    client.cookies.clear()
    for path in [
        "/api/admin/dashboards",
        "/api/admin/monitoring",
        "/api/analytics/stats",
        "/api/projects?status=&include_archived=true",
    ]:
        assert (
            await client.get(path, headers={"Authorization": "Bearer ltp0374-admin-token"})
        ).status_code == 401, path
    # Archive controls listing, not the existing published permalink policy.
    assert (await client.get("/api/projects/hidden")).status_code == 200
    assert (await client.put("/api/analytics/profile", json={"title": "attack"})).status_code == 401
    assert (await client.put("/api/projects/alpha", json=project_values())).status_code == 401
    assert (
        await client.post("/api/upload", files={"file": ("x.png", b"fake", "image/png")})
    ).status_code == 401
    assert (
        await client.post(
            "/api/admin/agent/chat", json={"command": "x", "conversation_id": str(uuid4())}
        )
    ).status_code == 401
    assert (await client.post("/api/analytics/login", json={"dev_bypass": True})).status_code == 401


async def test_cross_origin_put_patch_delete_are_denied(system):
    client, *_ = system
    for method, path in [
        ("PUT", "/api/analytics/profile"),
        ("PATCH", "/api/admin/agent/proposals/fake"),
        ("DELETE", "/api/admin/dashboards/access"),
    ]:
        assert (
            await client.request(method, path, json={}, headers={"Origin": "https://attacker.test"})
        ).status_code == 403


async def test_lost_first_response_recovers_by_conversation_and_lease(system):
    client, app, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Recover me"})]
        )
    )["proposal"]
    response = await client.get("/api/admin/agent/conversations/" + p["conversation_id"])
    assert response.status_code == 200 and response.json()["id"] == p["id"]
    assert await response.aread()


async def test_invalid_refinement_preserves_prior_operations(system):
    client, app, model, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"title": "Keep me"})]
        )
    )["proposal"]
    model.turns = [[call("update_project", project_id="alpha", changes={"status": "delete"})]]
    r = await client.post(
        "/api/admin/agent/chat",
        json={
            "command": "bad refine",
            "conversation_id": p["conversation_id"],
            "proposal_id": p["id"],
            "revision": p["revision"],
        },
    )
    assert r.status_code == 503
    assert r.json()["detail"]["proposal"]["operations"] == p["operations"]
    assert (await app.state.admin_store.read("project", "alpha"))["title"] == "Alpha"


async def test_dashboard_delete_is_reviewed_and_keeps_statistics(system):
    client, app, *_ = system
    p = (await prepare(system, [call("delete_dashboard", dashboard_id="access")]))["proposal"]
    assert await app.state.admin_store.read("dashboard", "access") is not None
    assert (await decide(client, p)).status_code == 200
    assert await app.state.admin_store.read("dashboard", "access") is None
    assert (await client.get("/api/analytics/stats")).status_code == 200


async def test_safe_html_and_revision_conflict_on_manual_editor(system):
    client, app, *_ = system
    original = await app.state.admin_store.read("project", "alpha")
    payload = {
        **original,
        "body_html": '<h2>Safe</h2><p>Shared renderer</p><img src="javascript:bad" onerror="bad()">',
    }
    r = await client.put("/api/projects/alpha", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["sections"][0]["paragraphs"] == ["Shared renderer"]
    assert "onerror" not in r.json()["body_html"]
    assert (await client.put("/api/projects/alpha", json=payload)).status_code == 409


async def test_queued_effect_recovery_needs_approved_owner_and_never_repeats(system):
    client, app, *_ = system
    p = (
        await prepare(
            system, [call("send_admin_alert", subject="Queued", message="Only after approval")]
        )
    )["proposal"]
    assert (
        await client.post("/api/admin/agent/proposals/" + p["id"] + "/complete-effects")
    ).status_code == 409
    await app.state.admin_store.decide(
        "admin@example.test", p["id"], p["revision"], p["digest"], True, str(uuid4())
    )
    publisher = AsyncMock(return_value={"status": "published", "message_id": "fixture"})
    app.state.admin_dispatcher.alerts.send_alert = publisher
    r = await client.post("/api/admin/agent/proposals/" + p["id"] + "/complete-effects")
    assert r.status_code == 200 and r.json()["effects"][0]["status"] == "published"
    await client.post("/api/admin/agent/proposals/" + p["id"] + "/complete-effects")
    publisher.assert_awaited_once()


async def test_reorder_detects_new_category_member_before_approval(system):
    client, app, _, sessions, *_ = system
    p = (
        await prepare(
            system,
            [call("reorder_projects", category="Academic project", project_ids=["beta", "alpha"])],
        )
    )["proposal"]
    async with sessions() as s, s.begin():
        s.add(ProjectRecord(**project_values("new-member", order=3)))
    assert (await decide(client, p)).status_code == 409
    assert (await app.state.admin_store.read("project", "alpha"))["display_order"] == 0


async def test_logs_have_real_correlated_spans_without_prompt_content(system, caplog):
    import logging

    caplog.set_level(logging.INFO, logger="admin.telemetry")
    import json

    client, app, *_ = system
    response = await prepare(
        system,
        [
            call(
                "update_project",
                project_id="alpha",
                changes={"summary": "private-source-text-should-not-be-logged"},
            )
        ],
        command="private-request-text-should-not-be-logged",
    )
    spans = [json.loads(r.message) for r in caplog.records if r.name == "admin.telemetry"]
    assert any(
        s["trace_id"] == response["trace_id"] and s["name"] == "admin.prepare" for s in spans
    )
    assert any(s["name"] == "admin.tool.prepare" for s in spans)
    assert "private-source-text-should-not-be-logged" not in caplog.text
    assert "private-request-text-should-not-be-logged" not in caplog.text


@pytest.mark.live
@pytest.mark.skipif(
    os.getenv("RUN_LIVE_ADMIN_TESTS") != "1", reason="Explicit live-model opt-in only"
)
async def test_live_gemini_prepares_and_refines_synthetic_project_without_writing(system):
    from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter

    configured = Settings()
    if not configured.gemini_api_key.get_secret_value():
        pytest.skip("No configured Gemini key")
    client, app, *_ = system
    live = AdminAgentGeminiAdapter(
        configured.gemini_api_key.get_secret_value(),
        [m.strip() for m in configured.gemini_models.split(",")],
        30,
    )
    app.state.admin_agent.model = live
    try:
        conversation_id = str(uuid4())
        r = await client.post(
            "/api/admin/agent/chat",
            json={
                "conversation_id": conversation_id,
                "command": "Read project alpha and prepare changing only its title to Live reviewed draft. Use the update_project tool. Do not approve or publish.",
            },
        )
        assert r.status_code == 200, r.text
        p = r.json()["proposal"]
        assert p["operations"] and p["operations"][0]["after"]["title"] == "Live reviewed draft"
        r = await client.post(
            "/api/admin/agent/chat",
            json={
                "conversation_id": conversation_id,
                "proposal_id": p["id"],
                "revision": p["revision"],
                "command": "Revise that same draft title to Live final draft. Preserve everything else and use the update_project tool.",
            },
        )
        assert r.status_code == 200, r.text
        final = r.json()["proposal"]
        assert final["operations"][0]["after"]["title"] == "Live final draft"
        assert (await app.state.admin_store.read("project", "alpha"))["title"] == "Alpha"
        assert (await decide(client, final, False)).status_code == 200
    finally:
        await live.close()


async def test_archiving_preserves_existing_article_html_sections_and_metadata_exactly(system):
    client, app, _, sessions, *_ = system
    async with sessions() as session, session.begin():
        project = await session.get(ProjectRecord, "alpha")
        project.body_html = '<h2 style="color:green">Legacy layout</h2><p>Keep exactly.</p>'
        project.sections = [{"heading": "Legacy knowledge", "paragraphs": ["Curated section text"]}]
    before = await app.state.admin_store.read("project", "alpha")
    response = await client.put("/api/projects/alpha", json={**before, "archive": True})
    assert response.status_code == 200, response.text
    after = await app.state.admin_store.read("project", "alpha")
    assert {k: v for k, v in after.items() if k not in {"archive", "revision"}} == {
        k: v for k, v in before.items() if k not in {"archive", "revision"}
    }


async def test_archive_restore_publish_use_same_approval_boundary(system):
    client, app, *_ = system
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"archive": True})]
        )
    )["proposal"]
    assert (await decide(client, p)).status_code == 200
    assert "alpha" not in [r["id"] for r in (await client.get("/api/projects")).json()]
    p = (
        await prepare(
            system,
            [
                call(
                    "update_project",
                    project_id="alpha",
                    changes={"archive": False, "status": "draft"},
                )
            ],
        )
    )["proposal"]
    assert (await decide(client, p)).status_code == 200
    assert "alpha" not in [r["id"] for r in (await client.get("/api/projects")).json()]
    cookies = dict(client.cookies)
    client.cookies.clear()
    assert (await client.get("/api/projects/alpha")).status_code == 401
    client.cookies.update(cookies)
    p = (
        await prepare(
            system, [call("update_project", project_id="alpha", changes={"status": "published"})]
        )
    )["proposal"]
    assert (await decide(client, p)).status_code == 200
    assert "alpha" in [r["id"] for r in (await client.get("/api/projects")).json()]
    assert (await app.state.admin_store.read("project", "alpha"))["display_order"] == 0


async def test_document_upload_becomes_source_context_without_writing_live_content(system):
    import json

    client, app, model, *_ = system
    model.turns = [[call("update_account_profile", changes={"title": "Document based draft"})], []]
    r = await client.post(
        "/api/admin/agent/chat-upload",
        data={
            "payload": json.dumps(
                {"command": "Use this source to draft my title", "conversation_id": str(uuid4())}
            )
        },
        files={"file": ("notes.txt", b"Synthetic evidence: document-based title", "text/plain")},
    )
    assert r.status_code == 200, r.text
    assert "Synthetic evidence: document-based title" in model.commands[0]
    assert (await app.state.admin_store.read("profile", "main"))["title"] == "Engineer"
    assert (await decide(client, r.json()["proposal"], False)).status_code == 200


async def test_oversized_and_unreadable_uploads_never_start_a_proposal(system):
    import json

    client, app, model, *_ = system
    for content, name, status in [
        (b"x" * (8 * 1024 * 1024 + 1), "big.txt", 413),
        (b"broken", "bad.pdf", 422),
        (b"legacy", "old.doc", 422),
        (b"a" * 60001, "too-long.txt", 422),
    ]:
        r = await client.post(
            "/api/admin/agent/chat-upload",
            data={
                "payload": json.dumps({"command": "Use source", "conversation_id": str(uuid4())})
            },
            files={"file": (name, content, "application/octet-stream")},
        )
        assert r.status_code == status
    assert model.commands == []


@pytest.mark.live
@pytest.mark.skipif(
    os.getenv("RUN_LIVE_ADMIN_TESTS") != "1", reason="Explicit live-model opt-in only"
)
@pytest.mark.parametrize("resource", ["profile", "dashboard"])
async def test_live_gemini_vietnamese_profile_and_dashboard_refinement(system, resource):
    from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter

    configured = Settings()
    if not configured.gemini_api_key.get_secret_value():
        pytest.skip("No configured Gemini key")
    client, app, *_ = system
    live = AdminAgentGeminiAdapter(
        configured.gemini_api_key.get_secret_value(),
        [m.strip() for m in configured.gemini_models.split(",")],
        30,
    )
    app.state.admin_agent.model = live
    target = "main" if resource == "profile" else "live-review"
    before = await app.state.admin_store.read(resource, target)
    instruction = (
        "Đi tới menu Account Profile, đọc hồ sơ hiện tại rồi chuẩn bị đổi duy nhất title thành Live profile first. Dùng tool navigation và update_account_profile. Giữ nguyên các thông tin khác."
        if resource == "profile"
        else "Đọc dashboard hiện tại rồi chuẩn bị tạo dashboard mới ID live-review, tên Live dashboard first, description trống, path_filter trống, một widget ID views, title Views, metric total_views, chart stat, width full. Dùng create_dashboard."
    )
    try:
        conversation_id = str(uuid4())
        response = await client.post(
            "/api/admin/agent/chat",
            json={"conversation_id": conversation_id, "command": instruction},
        )
        assert response.status_code == 200, response.text
        if resource == "profile":
            assert response.json()["navigate_to"] == "/admin/profile"
        p = response.json()["proposal"]
        assert len(p["operations"]) == 1 and p["operations"][0]["resource"] == resource
        assert p["operations"][0]["after"]["title"] == f"Live {resource} first"
        response = await client.post(
            "/api/admin/agent/chat",
            json={
                "conversation_id": conversation_id,
                "proposal_id": p["id"],
                "revision": p["revision"],
                "command": f"Tôi chưa đồng ý bản draft này. Hãy sửa tiếp title thành Live {resource} final, giữ nguyên mọi phần khác. Dùng tool update phù hợp để sửa đúng draft đang mở; chưa approve.",
            },
        )
        assert response.status_code == 200, response.text
        final = response.json()["proposal"]
        assert final["id"] == p["id"] and final["revision"] > p["revision"]
        assert final["operations"][0]["after"]["title"] == f"Live {resource} final"
        assert await app.state.admin_store.read(resource, target) == before
        assert (await decide(client, final, False)).status_code == 200
        assert await app.state.admin_store.read(resource, target) == before
    finally:
        await live.close()


@pytest.mark.parametrize("explicit_empty_html", [False, True])
async def test_create_from_sections_preserves_article_before_and_after_approval(
    system, explicit_empty_html
):
    client, app, *_ = system
    new = {
        k: v
        for k, v in project_values("section-article").items()
        if k not in {"revision", "display_order", "status", "body_html"}
    }
    if explicit_empty_html:
        new["body_html"] = ""
    p = (await prepare(system, [call("create_project", project=new)]))["proposal"]
    candidate = p["operations"][0]["after"]
    assert candidate["sections"] == new["sections"]
    assert "<h2>Original</h2><p>Original article</p>" == candidate["body_html"]
    assert await app.state.admin_store.read("project", "section-article") is None
    assert (await decide(client, p)).status_code == 200
    saved = await app.state.admin_store.read("project", "section-article")
    assert (
        saved["sections"] == candidate["sections"] and saved["body_html"] == candidate["body_html"]
    )


async def prepare_document_post(system, *, filename="source.docx", images=1, target="document-article", update=False):
    import json

    from tests.document_helpers import article_docx, article_pdf
    client, app, model, *_ = system
    body = {**project_values(target), "title": "Document article", "status": "draft", "body_html": "<h2>Problem</h2><p>Original paragraph before the table.</p>", "thumbnail": ""}
    body.pop("revision", None)
    body.pop("display_order", None)
    if update:
        model.turns = [[call("update_project", project_id=target, changes={"body_html": body["body_html"]})], []]
    else:
        model.turns = [[call("create_project", project=body)], []]
    raw = article_pdf() if filename.endswith(".pdf") else article_docx(images)
    response = await client.post("/api/admin/agent/chat-upload", data={"payload": json.dumps({"command": "Import this article with its embedded images for review", "conversation_id": str(uuid4())})}, files={"file": (filename, raw, "application/octet-stream")})
    assert response.status_code == 200, response.text
    return response.json()["proposal"]


def configure_document_s3(app, client=None):
    from tests.document_helpers import MemoryS3
    s3 = client or MemoryS3()
    media = app.state.media_storage
    media.use_s3 = True
    media.s3_bucket_name = "fixture-bucket"
    media.cdn_base_url = "https://cdn.example.test"
    media._s3_client = s3
    return s3


@pytest.mark.parametrize("filename", ["source.docx", "source.pdf"])
async def test_document_image_preview_is_private_and_reject_never_uploads(system, filename):
    client, app, model, *_ = system
    s3 = configure_document_s3(app)
    p = await prepare_document_post(system, filename=filename)
    op = p["operations"][0]
    assert op["assets"] and op["assets"][0]["preview_url"] in op["after"]["body_html"]
    assert op["assets"][0]["data_base64"] not in model.commands[0]
    image_url = op["assets"][0]["preview_url"]
    assert (await client.get(image_url)).status_code == 200
    cookies = dict(client.cookies)
    client.cookies.clear()
    assert (await client.get(image_url)).status_code == 401
    client.cookies.update(cookies)
    assert (await app.state.admin_store.read("project", "document-article")) is None
    assert (await decide(client, p, False)).json()["status"] == "rejected"
    assert s3.uploads == [] and (await app.state.admin_store.read("project", "document-article")) is None


async def test_document_approve_uploads_then_saves_resolved_article_once(system):
    client, app, *_ = system
    s3 = configure_document_s3(app)
    p = await prepare_document_post(system)
    key = str(uuid4())
    response = await decide(client, p, key=key)
    assert response.status_code == 200 and response.json()["status"] == "applied", response.text
    saved = await app.state.admin_store.read("project", "document-article")
    assert saved["status"] == "draft" and "https://cdn.example.test/images/document-" in saved["body_html"]
    assert "/api/admin/agent/proposals/" not in saved["body_html"] and len(s3.uploads) == 1
    assert response.json()["effects"][0]["result"]["assets"][0]["url"] in saved["body_html"]
    assert (await decide(client, p, key=key)).json()["status"] == "applied"
    assert len(s3.uploads) == 1


async def test_document_missing_credentials_saves_nothing_and_explicit_retry_recovers(system, monkeypatch):
    from botocore.exceptions import NoCredentialsError
    client, app, *_ = system
    s3 = configure_document_s3(app)
    original = app.state.media_storage.store_document_image
    monkeypatch.setattr(app.state.media_storage, "store_document_image", lambda _: (_ for _ in ()).throw(NoCredentialsError()))
    p = await prepare_document_post(system)
    first = (await decide(client, p)).json()
    assert first["status"] == "apply_failed" and "credentials" in first["effects"][0]["result"]["message"]
    assert (await app.state.admin_store.read("project", "document-article")) is None
    assert (await client.post(f"/api/admin/agent/proposals/{p['id']}/reject", json={"revision": p["revision"], "digest": p["digest"], "idempotency_key": str(uuid4())})).status_code == 409
    monkeypatch.setattr(app.state.media_storage, "store_document_image", original)
    retry = await client.post(f"/api/admin/agent/proposals/{p['id']}/complete-effects")
    assert retry.status_code == 200 and retry.json()["status"] == "applied", retry.text
    assert len(s3.uploads) == 1


async def test_document_unknown_upload_is_not_auto_replayed_and_retry_checks_digest(system):
    client, app, *_ = system
    s3 = configure_document_s3(app)
    s3.fail_after_put = True
    p = await prepare_document_post(system)
    key = str(uuid4())
    first = (await decide(client, p, key=key)).json()
    assert first["status"] == "apply_failed" and first["effects"][0]["status"] == "unknown"
    assert (await app.state.admin_store.read("project", "document-article")) is None
    assert len(s3.uploads) == 1
    await decide(client, p, key=key)
    assert len(s3.uploads) == 1
    s3.fail_after_put = False
    retry = (await client.post(f"/api/admin/agent/proposals/{p['id']}/complete-effects")).json()
    assert retry["status"] == "applied" and len(s3.uploads) == 1


async def test_document_second_image_failure_never_saves_partial_article(system):
    client, app, *_ = system
    s3 = configure_document_s3(app)
    s3.fail_second = True
    p = await prepare_document_post(system, images=2)
    first = (await decide(client, p)).json()
    assert first["status"] == "apply_failed" and len(s3.uploads) == 1
    assert (await app.state.admin_store.read("project", "document-article")) is None
    s3.fail_second = False
    retry = (await client.post(f"/api/admin/agent/proposals/{p['id']}/complete-effects")).json()
    assert retry["status"] == "applied" and len(s3.uploads) == 2
    assert (await app.state.admin_store.read("project", "document-article"))["body_html"].count("https://cdn.example.test/") == 2


async def test_document_rechecks_live_snapshot_after_upload(system):
    import threading
    client, app, *_ = system
    s3 = configure_document_s3(app)
    started = asyncio.Event()
    release = threading.Event()
    loop = asyncio.get_running_loop()
    def during_upload():
        loop.call_soon_threadsafe(started.set)
        assert release.wait(5)
    s3.on_upload = during_upload
    p = await prepare_document_post(system, target="alpha", update=True)
    decision = asyncio.create_task(decide(client, p))
    await asyncio.wait_for(started.wait(), 5)
    async with app.state.sessions() as session, session.begin():
        await session.execute(text("UPDATE projects SET title='Concurrent manual edit', revision=revision+1 WHERE id='alpha'"))
    release.set()
    response = await decision
    assert response.json()["status"] == "apply_failed" and response.json()["effects"][0]["status"] == "conflict"
    saved = await app.state.admin_store.read("project", "alpha")
    assert saved["title"] == "Concurrent manual edit" and "document-" not in saved["body_html"]


async def test_manual_publish_unpublish_preserves_article_and_public_order(system):
    client, app, *_ = system
    before = await app.state.admin_store.read("project", "beta")
    response = await client.put("/api/projects/beta", json={**before, "status": "draft"})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert {k: v for k, v in draft.items() if k not in {"status", "revision"}} == {k: v for k, v in before.items() if k not in {"status", "revision"}}
    cookies = dict(client.cookies)
    client.cookies.clear()
    assert "beta" not in [p["id"] for p in (await client.get("/api/projects")).json()]
    assert (await client.get("/api/projects/beta")).status_code == 401
    assert (await client.put("/api/projects/beta", json={**draft, "status": "published"})).status_code == 401
    client.cookies.update(cookies)
    response = await client.put("/api/projects/beta", json={**draft, "status": "published"})
    assert response.status_code == 200, response.text
    published = response.json()
    assert published["display_order"] == before["display_order"] == 2
    assert (await client.put("/api/projects/beta", json={**draft, "status": "published"})).status_code == 409
    client.cookies.clear()
    public = (await client.get("/api/projects")).json()
    assert [p["id"] for p in public if p["project_type"] == "Academic project"] == ["alpha", "beta"]
    assert (await client.get("/api/projects/beta")).status_code == 200
    assert {k: v for k, v in published.items() if k not in {"status", "revision"}} == {k: v for k, v in before.items() if k not in {"status", "revision"}}
