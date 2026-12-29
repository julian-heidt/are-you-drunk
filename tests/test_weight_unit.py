import json
import shutil
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SCRIPT = TESTS.parent / "app" / "static" / "js" / "script.js"
HARNESS = TESTS / "weight_unit_dom.js"

# The template ships value="185" for #weight, read as lbs.
DEFAULT_LBS = 185
DEFAULT_KG = 84  # round(185 / 2.20462)


def run_page(storage, clicks=()):
    """Load script.js with saved storage, click unit buttons, return the field."""
    if shutil.which("node") is None:
        pytest.fail("node is required to run the weight unit JS test")
    result = subprocess.run(
        [
            "node",
            str(HARNESS),
            str(SCRIPT),
            json.dumps(storage),
            json.dumps(list(clicks)),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_fresh_load_shows_default_lbs():
    """With nothing saved the field holds the default in lbs."""
    state = run_page({})
    assert state == {"value": str(DEFAULT_LBS), "display": "lbs", "unit": None}


def test_reload_in_kg_shows_kg_value():
    """A reload with kg saved shows the default converted to kg, not 185."""
    state = run_page({"unit": "kg"})
    assert state["value"] == str(DEFAULT_KG)
    assert state["display"] == "kg"


def test_toggle_back_to_lbs_gives_185():
    """Switching from a reloaded kg field to lbs returns the default 185."""
    state = run_page({"unit": "kg"}, clicks=["lbs"])
    assert state["value"] == str(DEFAULT_LBS)
    assert state["display"] == "lbs"


def test_kg_click_while_kg_keeps_value():
    """Clicking the already active kg button leaves the kg value alone."""
    state = run_page({"unit": "kg"}, clicks=["kg"])
    assert state["value"] == str(DEFAULT_KG)
