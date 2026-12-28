import re

import pytest
from main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def script_nonce(response):
    """Return the nonce from the response's script-src, or None."""
    policy = response.headers["Content-Security-Policy"]
    match = re.search(r"script-src[^;]*'nonce-([^']+)'", policy)
    return match.group(1) if match else None


@pytest.mark.parametrize(
    "name,expected",
    [
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ],
)
def test_static_security_headers_set(client, name, expected):
    """Each fixed security header is on the homepage response."""
    response = client.get("/")
    assert response.headers[name] == expected


def test_csp_names_expected_sources(client):
    """The policy lists the self, Google Fonts and nonce sources it needs."""
    policy = client.get("/").headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com" in policy
    assert "font-src https://fonts.gstatic.com" in policy
    assert "'unsafe-inline'" not in policy.split("style-src")[0]


def test_script_src_is_self_plus_nonce(client):
    """script-src is exactly 'self' and one nonce, with nothing else added."""
    policy = client.get("/").headers["Content-Security-Policy"]
    directive = re.search(r"script-src ([^;]*)", policy).group(1)
    assert re.fullmatch(r"'self' 'nonce-[A-Za-z0-9_-]+'", directive)


def test_script_nonce_changes_per_request(client):
    """Each response gets a fresh nonce in script-src."""
    first = script_nonce(client.get("/"))
    second = script_nonce(client.get("/"))
    assert first and second
    assert first != second


def test_headers_present_on_api_response(client):
    """The policy also covers JSON responses, not only the page."""
    response = client.post(
        "/api/calculate",
        json={"weight": 70, "gender": "male", "current_drinks": 0},
    )
    assert "Content-Security-Policy" in response.headers
