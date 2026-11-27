import pytest

from app.adapters.outbound.content import embed_video_links, normalize_project, video_embed_url

EMBED = "https://www.youtube.com/embed/dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "link",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtube.com/watch?v=dQw4w9WgXcQ&t=42s",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ?si=abc",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "https://www.youtube.com/embed/dQw4w9WgXcQ",
    ],
)
def test_youtube_links_become_the_embed_url(link):
    assert video_embed_url(link) == EMBED


def test_drive_links_become_the_preview_url():
    assert (
        video_embed_url("https://drive.google.com/file/d/1AbC_d-9/view?usp=sharing")
        == "https://drive.google.com/file/d/1AbC_d-9/preview"
    )


@pytest.mark.parametrize(
    "link",
    [
        "http://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://evil.test/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=short",
        "https://user:pw@www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/playlist?list=PL123",
        "not a link",
    ],
)
def test_unsupported_links_are_not_embedded(link):
    assert video_embed_url(link) is None


def test_a_paragraph_holding_only_a_video_link_becomes_an_embed():
    plain = "<p>https://youtu.be/dQw4w9WgXcQ</p>"
    linked = '<p><a href="https://youtu.be/dQw4w9WgXcQ" rel="noopener">https://youtu.be/dQw4w9WgXcQ</a></p>'
    expected = f'<iframe class="ql-video" src="{EMBED}"></iframe>'
    assert embed_video_links(plain) == expected
    assert embed_video_links(linked) == expected


def test_links_inside_prose_stay_links():
    html = '<p>Watch https://youtu.be/dQw4w9WgXcQ for the demo.</p><p><a href="https://youtu.be/dQw4w9WgXcQ">the demo</a></p>'
    assert embed_video_links(html) == html


def test_saved_article_keeps_a_captioned_video_figure():
    body = (
        "<h2>Demo</h2>"
        '<figure><iframe class="ql-video" src="https://www.youtube.com/watch?v=dQw4w9WgXcQ"></iframe>'
        "<figcaption>Walkthrough of the feature.</figcaption></figure>"
        '<iframe src="https://evil.test/embed/x"></iframe>'
    )
    saved = normalize_project({}, {"body_html": body})
    assert (
        f'<figure><iframe class="ql-video" src="{EMBED}"></iframe>'
        "<figcaption>Walkthrough of the feature.</figcaption></figure>"
    ) in saved["body_html"]
    assert "evil.test" not in saved["body_html"]
    assert saved["sections"] == [{"heading": "Demo", "paragraphs": ["Walkthrough of the feature."]}]


def test_admin_agent_body_edit_can_insert_a_video_by_its_link():
    from app.adapters.outbound.content import apply_body_edits

    body = apply_body_edits(
        "<h2>Demo</h2><p>Intro.</p>",
        [
            {
                "action": "insert_after",
                "find": "<p>Intro.</p>",
                "html": '<figure><iframe class="ql-video" src="https://youtu.be/dQw4w9WgXcQ"></iframe><figcaption>Demo.</figcaption></figure>',
            }
        ],
    )
    saved = normalize_project({}, {"body_html": body})["body_html"]
    assert f'<figure><iframe class="ql-video" src="{EMBED}"></iframe><figcaption>Demo.</figcaption></figure>' in saved
