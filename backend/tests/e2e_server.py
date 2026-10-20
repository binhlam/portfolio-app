"""Browser-test server. Refuses every non-test database. No real model/AWS calls."""

import json
import os
from uuid import uuid4

from fastapi import Request
from sqlalchemy import text

from app.adapters.outbound.persistence.models import (
    AboutProfile,
    AdminDashboardRecord,
    ProjectRecord,
    User,
)
from app.application.ports.admin_agent import AdminAgentModelTurn, AdminAgentToolCall
from app.bootstrap import create_app
from app.config import Settings
from tests.admin_helpers import database_settings

url = os.environ["PORTFOLIO_TEST_DATABASE_URL"]
assert url.split("?")[0].endswith("_test"), "E2E server only accepts a disposable test database"
app = create_app(
    Settings(
        _env_file=None,
        **database_settings(url),
        gemini_models="fixture",
        gemini_api_key="",
        allow_dev_admin_login=True,
    )
)


class BrowserFixtureModel:
    async def react_step(self, command, history, tools):
        if history:
            return AdminAgentModelTurn(
                "", (), "Draft prepared. Continue refining or choose Approve / Reject."
            )
        context = json.loads(command)
        message = context["conversation"][-1]["text"]
        calls = []

        def add(name, **args):
            calls.append(AdminAgentToolCall(str(uuid4()), name, args))

        if message.startswith("title "):
            add("update_project", project_id="alpha", changes={"title": message[6:]})
        elif message == "archive alpha":
            add("update_project", project_id="alpha", changes={"archive": True})
        elif message.startswith("profile "):
            add("navigate_admin_page", page="profile")
            add("update_account_profile", changes={"title": message[8:]})
        elif message.startswith("dashboard "):
            dashboard = {
                "title": message[10:],
                "description": "A configurable admin dashboard",
                "widgets": [
                    {
                        "id": "views",
                        "title": "Total Views",
                        "metric": "total_views",
                        "chart": "stat",
                        "width": "half",
                    },
                    {
                        "id": "trend",
                        "title": "Daily visitors",
                        "metric": "daily_views",
                        "chart": "line",
                        "width": "full",
                    },
                ],
                "path_filter": "",
            }
            if any(o["resource"] == "dashboard" for o in context["pending_changes"]):
                add("update_dashboard", dashboard_id="custom", dashboard=dashboard)
            else:
                add("create_dashboard", dashboard_id="custom", dashboard=dashboard)
        return AdminAgentModelTurn(
            "", tuple(calls), "Use the review buttons to approve or reject the draft."
        )


app.state.admin_agent.model = BrowserFixtureModel()


@app.post("/__test__/reset")
async def reset(request: Request):
    if request.client.host not in {"127.0.0.1", "::1"}:
        raise RuntimeError("Local test client only")
    async with app.state.sessions() as session, session.begin():
        await session.execute(
            text(
                "TRUNCATE admin_effects,admin_proposals,admin_conversations,admin_sessions,admin_dashboards,page_views,projects,about_profile,users RESTART IDENTITY"
            )
        )
        for i, (id, title, archived) in enumerate(
            [
                ("alpha", "Alpha project", False),
                ("hidden", "Archived project", True),
                ("beta", "Beta project", False),
            ]
        ):
            session.add(
                ProjectRecord(
                    id=id,
                    title=title,
                    summary="An evidence-backed project summary.",
                    year="2024",
                    context="Academic team project",
                    project_type="Academic project",
                    technologies=["Python", "PostgreSQL"],
                    thumbnail="",
                    contributions=["Built the API"],
                    sections=[
                        {
                            "heading": "What I worked on",
                            "paragraphs": [
                                "The original article remains unchanged until approval."
                            ],
                        }
                    ],
                    evidence=[],
                    limitations=["Prototype"],
                    status="published",
                    body_html="<h2>What I worked on</h2><p>The original article remains unchanged until approval.</p>",
                    archive=archived,
                    display_order=i,
                    revision=1,
                )
            )
        session.add(
            AboutProfile(
                id="main",
                name="Thai Binh Lam",
                title="Engineer",
                body=["Original profile"],
                experience=[{"company": "Existing team", "role": "Engineer"}],
                education=[],
                tech_stack=[],
                revision=1,
            )
        )
        session.add(User(username="Admin", email="ltb0374@gmail.com", role="admin"))
        session.add(
            AdminDashboardRecord(
                id="access",
                title="Access Dashboard",
                description="Portfolio analytics",
                path_filter="",
                widgets=[
                    {
                        "id": "views",
                        "title": "Total Views",
                        "metric": "total_views",
                        "chart": "stat",
                        "width": "half",
                    }
                ],
                revision=1,
            )
        )
    return {"status": "reset"}
