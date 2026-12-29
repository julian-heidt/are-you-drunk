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
