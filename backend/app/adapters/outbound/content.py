"""Sanitize authored HTML and derive the same article text for public MCP retrieval."""

import re
from html import escape
from html import unescape as html_unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

import bleach

TAGS = {
    "p",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "blockquote",
    "pre",
    "code",
    "ul",
    "ol",
    "li",
    "a",
    "img",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "hr",
    "figure",
    "figcaption",
    "div",
    "span",
    "iframe",
}


def safe_url(value: str, *, image: bool = False) -> bool:
    if not value:
        return True
    parsed = urlparse(value)
    return (value.startswith("/") and not value.startswith("//")) or (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
    )


def allowed_attribute(tag, name, value):
    if name in {"alt", "title", "colspan", "rowspan"}:
        return True
    if name == "class":
        return value in {"ql-video", "ql-align-center", "ql-align-right", "ql-syntax"}
    if tag == "iframe" and name == "src":
        url = urlparse(value)
        return url.scheme == "https" and (
            (url.hostname == "www.youtube.com" and url.path.startswith("/embed/"))
            or (
                url.hostname == "drive.google.com"
                and url.path.startswith("/file/d/")
                and url.path.endswith("/preview")
            )
        )
    return name in {"src", "href"} and tag in {"img", "a"} and safe_url(value)


_YOUTUBE_ID = r"[A-Za-z0-9_-]{11}"
_VIDEO_URL = r"https://[^\s\"'<>]+"


def video_embed_url(value: str) -> str | None:
    """Return the embeddable URL for a supported YouTube or Google Drive link, else None."""
    try:
        url = urlparse(html_unescape(value.strip()))
    except ValueError:
        return None
    if url.scheme != "https" or url.username or url.password:
        return None
    host = (url.hostname or "").removeprefix("www.").removeprefix("m.")
    video_id = None
    if host == "youtu.be":
        video_id = url.path.strip("/")
    elif host in {"youtube.com", "youtube-nocookie.com"}:
        if url.path == "/watch":
            video_id = (parse_qs(url.query).get("v") or [""])[0]
        else:
            parts = url.path.strip("/").split("/")
            if len(parts) == 2 and parts[0] in {"embed", "shorts", "live"}:
                video_id = parts[1]
    elif host == "drive.google.com":
        match = re.fullmatch(r"/file/d/([A-Za-z0-9_-]+)(?:/[a-z]*)?", url.path)
        return f"https://drive.google.com/file/d/{match.group(1)}/preview" if match else None
    if video_id and re.fullmatch(_YOUTUBE_ID, video_id):
        return f"https://www.youtube.com/embed/{video_id}"
    return None


def embed_video_links(value: str) -> str:
    """Turn a paragraph that holds only a supported video link into a playable embed, and point
    an iframe that carries a watch/share link at the embeddable URL. Other content is untouched."""

    def iframe(match: re.Match) -> str:
        embed = video_embed_url(match.group(2))
        return f"{match.group(1)}{escape(embed, quote=True)}{match.group(3)}" if embed else match.group(0)

    def paragraph(match: re.Match) -> str:
        embed = video_embed_url(match.group("href") or match.group("text"))
        if not embed or (match.group("href") and video_embed_url(match.group("text")) is None):
            return match.group(0)
        return f'<iframe class="ql-video" src="{escape(embed, quote=True)}"></iframe>'

    value = re.sub(r'(<iframe\b[^>]*?\bsrc=")([^"]*)(")', iframe, value, flags=re.I)
    return re.sub(
        rf'<p>\s*(?:<a\b[^>]*?\bhref="(?P<href>{_VIDEO_URL})"[^>]*>)?\s*(?P<text>{_VIDEO_URL})\s*(?:</a>)?\s*</p>',
        paragraph,
        value,
        flags=re.I,
    )


def sanitize_html(value: str) -> str:
    return bleach.clean(
        value,
        tags=TAGS,
        attributes=allowed_attribute,
        protocols={"https"},
        strip=True,
        strip_comments=True,
    )


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = []
        self.heading = "Article"
        self.parts = []
        self.buffer = []
        self.in_heading = False

    def flush(self):
        text = " ".join("".join(self.buffer).split())
        self.buffer = []
        if text:
            self.parts.append(text)

    def section(self):
        self.flush()
        if self.parts:
            self.sections.append({"heading": self.heading, "paragraphs": self.parts})
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.section()
            self.in_heading = True
        elif tag in {"p", "li", "tr", "blockquote", "pre", "br"}:
            self.flush()

    def handle_endtag(self, tag):
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.heading = " ".join("".join(self.buffer).split())
            self.buffer = []
            self.in_heading = False
        elif tag in {"p", "li", "tr", "blockquote", "pre"}:
            self.flush()

    def handle_data(self, data):
        self.buffer.append(data)


def apply_body_edits(body_html: str, edits: list[dict]) -> str:
    """Apply exact-match edits in order. Each `find` must occur exactly once in the current body,
    so an ambiguous or stale edit fails instead of changing the wrong passage."""
    result = body_html or ""
    for number, edit in enumerate(edits, start=1):
        find = edit["find"]
        count = result.count(find)
        if count != 1:
            reason = "was not found" if count == 0 else f"matches {count} places; include more surrounding text"
            raise ValueError(f"Edit {number}: the find text {reason}. Copy it exactly from get_project body_html.")
        html = edit.get("html", "")
        replacement = {
            "replace": html,
            "insert_before": html + find,
            "insert_after": find + html,
            "delete": "",
        }[edit["action"]]
        start = result.index(find)
        result = result[:start] + replacement + result[start + len(find):]
    return result


def normalize_project(candidate: dict, changes: dict) -> dict:
    result = dict(candidate)
    if "body_html" in changes:
        result["body_html"] = sanitize_html(embed_video_links(changes["body_html"] or ""))
        parser = ArticleText()
        parser.feed(result["body_html"])
        parser.section()
        result["sections"] = parser.sections
    elif "sections" in changes:
        result["body_html"] = "".join(
            "<h2>"
            + escape(s["heading"])
            + "</h2>"
            + "".join("<p>" + escape(p) + "</p>" for p in s.get("paragraphs", []))
            for s in changes["sections"]
        )
    if "thumbnail" in changes and not safe_url(result.get("thumbnail") or "", image=True):
        raise ValueError("Thumbnail must use HTTPS or a local asset path.")
    return result
