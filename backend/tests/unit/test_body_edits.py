import pytest
from pydantic import ValidationError

from app.adapters.inbound.http.admin_schemas import BodyEdit
from app.adapters.outbound.content import apply_body_edits

BODY = "<h2>Intro</h2><p>One lookup.</p><h2>Checks</h2><p>Table below.</p><table><tr><td>x</td></tr></table>"


def test_edits_apply_in_order_and_leave_the_rest_byte_identical():
    result = apply_body_edits(BODY, [
        {"action": "replace", "find": "One lookup.", "html": "A bounded loop."},
        {"action": "insert_before", "find": "<h2>Checks</h2>", "html": "<h2>New</h2><p>Added.</p>"},
        {"action": "insert_after", "find": "</table>", "html": "<p>After the table.</p>"},
    ])
    assert result == (
        "<h2>Intro</h2><p>A bounded loop.</p><h2>New</h2><p>Added.</p><h2>Checks</h2>"
        "<p>Table below.</p><table><tr><td>x</td></tr></table><p>After the table.</p>"
    )


def test_delete_removes_only_the_matched_text():
    assert apply_body_edits(BODY, [{"action": "delete", "find": "<p>Table below.</p>"}]) == BODY.replace("<p>Table below.</p>", "")


def test_later_edits_see_earlier_results():
    result = apply_body_edits("<p>a</p>", [
        {"action": "replace", "find": "a", "html": "b"},
        {"action": "replace", "find": "<p>b</p>", "html": "<p>c</p>"},
    ])
    assert result == "<p>c</p>"


@pytest.mark.parametrize("find, reason", [("missing", "was not found"), ("<h2>", "matches 2 places")])
def test_missing_or_ambiguous_find_fails_without_guessing(find, reason):
    with pytest.raises(ValueError, match=reason):
        apply_body_edits(BODY, [{"action": "replace", "find": find, "html": "x"}])


def test_whitespace_in_find_is_preserved():
    edit = BodyEdit.model_validate({"action": "replace", "find": " lookup.", "html": " loop."})
    assert edit.find == " lookup." and edit.html == " loop."


@pytest.mark.parametrize("data", [
    {"action": "replace", "find": "x"},
    {"action": "rewrite", "find": "x", "html": "y"},
    {"action": "delete", "find": ""},
    {"action": "delete", "find": "x", "extra": 1},
])
def test_body_edit_schema_rejects_invalid_edits(data):
    with pytest.raises(ValidationError):
        BodyEdit.model_validate(data)
