import pytest

from app.adapters.inbound.http.analytics_routes import PUBLIC_PAGE, TrackRequest


@pytest.mark.parametrize("path", ["/about", "/projects", "/projects/li-fung-image-document-similarity"])
def test_site_pages_are_counted(path):
    assert PUBLIC_PAGE.fullmatch(path)


@pytest.mark.parametrize("path", ["/", "/admin", "/wp-login.php", "/projects/", "/projects/a/b", "/projects/../x",
                                  "/about?x=1", "/somecompany", "/projects/" + "a" * 121, "about"])
def test_other_paths_are_ignored(path):
    assert not PUBLIC_PAGE.fullmatch(path)


def test_overlong_path_is_rejected_by_the_schema():
    with pytest.raises(ValueError):
        TrackRequest(path="/" + "a" * 300)
