import pytest
from pydantic import ValidationError

from app.adapters.inbound.http.admin_schemas import DashboardInput, ProfilePatch, ProjectPatch
from app.adapters.outbound.content import normalize_project


def test_html_and_sections_are_derived_from_one_sanitized_article():
    result = normalize_project(
        {"thumbnail": ""},
        {
            "body_html": '<h2>Work</h2><p>Implemented an API.</p><img src="javascript:evil" onerror="evil()"><iframe src="https://evil.test"></iframe>'
        },
    )
    assert result["sections"][0] == {"heading": "Work", "paragraphs": ["Implemented an API."]}
    assert (
        "javascript:" not in result["body_html"]
        and "onerror" not in result["body_html"]
        and "evil.test" not in result["body_html"]
    )


def test_sections_edit_updates_rendered_article():
    result = normalize_project(
        {"thumbnail": ""},
        {"sections": [{"heading": "A < B", "paragraphs": ["Keep <script> as text"]}]},
    )
    assert "<h2>A &lt; B</h2>" in result["body_html"] and "<script>" not in result["body_html"]


@pytest.mark.parametrize(
    "patch",
    [{"project_type": "Invalid"}, {"status": "deleted"}, {"title": None}, {"role": "admin"}],
)
def test_project_patch_rejects_invalid_fields(patch):
    with pytest.raises(ValidationError):
        ProjectPatch.model_validate(patch)


def test_dashboard_metric_chart_contract():
    with pytest.raises(ValidationError):
        DashboardInput.model_validate(
            {
                "title": "bad",
                "widgets": [
                    {"id": "views", "title": "Views", "metric": "total_views", "chart": "line"}
                ],
            }
        )


@pytest.mark.asyncio
async def test_oversized_draft_preserves_previous_operations():
    from unittest.mock import AsyncMock

    from app.application.use_cases.admin_workspace import PreparationWorkspace

    store = AsyncMock()
    store.read.return_value = None
    workspace = PreparationWorkspace(store, {"operations": []})
    with pytest.raises(ValueError, match="8 MB"):
        await workspace.stage("dashboard", "large", {"body": "x" * (8 * 1024 * 1024)}, create=True)
    assert workspace.operations == []


@pytest.mark.asyncio
async def test_operation_limit_preserves_previously_prepared_changes():
    from unittest.mock import AsyncMock

    from app.application.use_cases.admin_workspace import PreparationWorkspace

    store = AsyncMock()
    store.read.return_value = None
    workspace = PreparationWorkspace(store, {"operations": []})
    for i in range(30):
        await workspace.stage("dashboard", str(i), {"title": str(i)}, create=True)
    with pytest.raises(ValueError, match="30 changes"):
        await workspace.stage("dashboard", "extra", {"title": "extra"}, create=True)
    assert len(workspace.operations) == 30
    assert workspace.operations[-1]["target"] == "29"


@pytest.mark.parametrize("url", ["linkedin.com/in/example", "www.linkedin.com/in/example", "github.com/example"])
def test_cv_social_links_without_scheme_are_normalized(url):
    patch = ProfilePatch.model_validate({"linkedin": url})
    assert patch.linkedin == "https://" + url


@pytest.mark.parametrize("url", ["javascript:alert(1)", "linkedin.com.evil.test/in/example", "linkedin.com@evil.test/in/example", "//evil.test/path"])
def test_cv_link_normalization_does_not_accept_lookalike_hosts(url):
    from app.adapters.outbound.content import safe_url

    patch = ProfilePatch.model_validate({"linkedin": url})
    assert patch.linkedin == url
    assert not safe_url(patch.linkedin)


def test_profile_cv_blocks_match_public_and_editor_fields():
    profile = ProfilePatch.model_validate({
        "experience": [{"period": "2024 - 2026", "company": "Example", "role": "Engineer"}],
        "education": [{"institution": "Example university", "degree": "M.Sc.", "details": "Coursework"}],
        "tech_stack": [{"category": "Programming", "items": ["Python"]}],
    }).model_dump(exclude_unset=True)
    assert profile["tech_stack"][0]["items"] == ["Python"]
    with pytest.raises(ValidationError):
        ProfilePatch.model_validate({"tech_stack": [{"category": "Programming", "skills": ["Python"]}]})


def test_pinned_image_lookup_accepts_nullable_legacy_article_fields():
    from unittest.mock import Mock

    from app.application.use_cases.admin_workspace import PreparationWorkspace

    asset = {"sha256": "a" * 64, "preview_url": "/api/admin/agent/proposals/review/images/" + "a" * 64}
    workspace = PreparationWorkspace(Mock(), {"operations": [{"assets": [asset]}]})
    assert workspace.article_assets({"body_html": None, "thumbnail": None, "photo_base64": None}) == []
    assert workspace.article_assets({"body_html": None, "thumbnail": asset["preview_url"]}) == [asset]
