from starlette.requests import Request

from app.adapters.inbound.http.visitor_identity import public_ip, visitor_ip


def test_proxy_chain_uses_observed_peer_not_spoofed_first_or_cf_header():
    request = Request({"type": "http", "scheme": "https", "path": "/api/chat", "server": ("portfolio.test", 443),
                       "client": ("10.0.2.5", 8000), "headers": [(b"x-forwarded-for", b"6.6.6.6, 8.8.8.8, 10.0.1.5"), (b"cf-connecting-ip", b"7.7.7.7")]})
    assert visitor_ip(request) == "8.8.8.8"


def test_local_reserved_and_invalid_addresses_are_not_visitors():
    for value in ("127.0.0.1", "::1", "10.0.0.1", "172.16.1.1", "192.168.1.1", "unknown", "garbage"):
        assert public_ip(value) is None
    assert public_ip("2001:4860:4860::8888") == "2001:4860:4860::8888"


def test_a_claimed_local_origin_or_host_does_not_hide_a_public_visitor():
    for header in ((b"origin", b"http://localhost"), (b"origin", b"http://[invalid"), (b"host", b"localhost")):
        request = Request({"type": "http", "scheme": "https", "path": "/api/chat", "server": ("localhost", 443),
                           "client": ("10.0.2.5", 8000),
                           "headers": [header, (b"x-forwarded-for", b"8.8.8.8, 10.0.1.5")]})
        assert visitor_ip(request) == "8.8.8.8"
