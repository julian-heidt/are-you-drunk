from pathlib import Path

import pytest
from main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def test_privacy_page_returns_200(client):
    """/privacy answers 200 with an HTML page."""
    response = client.get("/privacy")
    assert response.status_code == 200
    assert response.mimetype == "text/html"


def test_privacy_page_sends_csp_header(client):
    """The privacy page carries the same Content-Security-Policy as the home page."""
    response = client.get("/privacy")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_privacy_keeps_fixed_headers(client):
    """The privacy page keeps the fixed security headers."""
    response = client.get("/privacy")
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_home_links_to_privacy_page(client):
    """The home page footer links to /privacy."""
    assert b'href="/privacy"' in client.get("/").data


def test_privacy_lists_contact_mailto(client):
    """The privacy page gives the contact address as a mailto link."""
    body = client.get("/privacy").get_data(as_text=True)
    assert 'href="mailto:drunkapp.privacy@protonmail.com"' in body
    assert ">drunkapp.privacy@protonmail.com<" in body


def test_privacy_names_cloudflare_cookies(client):
    """The cookie text links Cloudflare's cookie list, not a 'no cookies' claim."""
    body = client.get("/privacy").get_data(as_text=True)
    assert "cloudflare-cookies/" in body
    assert "cf_clearance" in body
    assert "sets no cookies" in body


def test_privacy_loads_saved_theme(client):
    """The privacy page loads theme.js so it follows the saved theme."""
    body = client.get("/privacy").get_data(as_text=True)
    assert "js/theme.js" in body


def test_theme_js_reads_saved_keys():
    """theme.js reads the saved theme and mode from local storage."""
    js = (Path(__file__).resolve().parents[1] / "app/static/js/theme.js").read_text()
    assert 'getItem("theme")' in js
    assert 'getItem("mode")' in js
