import hashlib
import os
import shutil

import pytest
from main import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def static_url(name, folder=None):
    """Return the expected hashed URL for a static file."""
    folder = folder or app.static_folder
    with open(os.path.join(folder, name), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:12]
    return f"/static/{name}?v={digest}"


def test_home_css_url_carries_file_hash(client):
    """The home page links style.css with the hash of its content."""
    body = client.get("/").get_data(as_text=True)
    assert static_url("css/style.css") in body


def test_home_script_url_carries_file_hash(client):
    """The home page loads script.js with the hash of its content."""
    body = client.get("/").get_data(as_text=True)
    assert static_url("js/script.js") in body


def test_privacy_css_url_carries_file_hash(client):
    """The privacy page links style.css with the hash of its content."""
    body = client.get("/privacy").get_data(as_text=True)
    assert static_url("css/style.css") in body


def test_stale_static_hash_is_no_store(client):
    """A static file asked for with an old hash is never cached."""
    response = client.get("/static/css/style.css?v=000000000000")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("query", ["", "?v=000000000000"])
def test_missing_static_file_is_no_store(client, query):
    """A 404 for a static file is never cached, with or without ?v=."""
    response = client.get(f"/static/css/does-not-exist.css{query}")
    assert response.status_code == 404
    assert response.headers["Cache-Control"] == "no-store"


def test_current_static_hash_not_no_store(client):
    """A static file asked for with its current hash stays cacheable."""
    response = client.get(static_url("css/style.css"))
    assert response.status_code == 200
    assert response.headers.get("Cache-Control") != "no-store"


def test_static_hash_changes_with_file(client, tmp_path, monkeypatch):
    """Editing a static file changes the hash in the page URL."""
    folder = tmp_path / "static"
    shutil.copytree(app.static_folder, folder)
    monkeypatch.setattr(app, "static_folder", str(folder))

    before = client.get("/").get_data(as_text=True)
    (folder / "css" / "style.css").write_text("body { color: red; }\n")
    after = client.get("/").get_data(as_text=True)

    assert static_url("css/style.css", str(folder)) in after
    assert static_url("css/style.css", str(folder)) not in before
