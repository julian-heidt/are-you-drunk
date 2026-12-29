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
# The lbs limits 50 and 500 as kg, rounded like the value conversion.
MIN_KG = 23  # round(50 / 2.20462)
MAX_KG = 227  # round(500 / 2.20462)


def run_page(storage, clicks=(), restored=None):
    """Load script.js with saved storage, click unit buttons, return the field.

    restored is the value the browser puts back into #weight on reload. It
    differs from the template default (185) after a reload with a typed value.
    """
    if shutil.which("node") is None:
        pytest.fail("node is required to run the weight unit JS test")
    args = [
        "node",
        str(HARNESS),
        str(SCRIPT),
        json.dumps(storage),
        json.dumps(list(clicks)),
    ]
    if restored is not None:
        args.append(str(restored))
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_fresh_load_shows_default_lbs():
    """With nothing saved the field holds the default in lbs."""
    state = run_page({})
    assert state["value"] == str(DEFAULT_LBS)
    assert state["display"] == "lbs"
    assert state["unit"] is None


def test_fresh_load_uses_lbs_limits():
    """With nothing saved the field limits are 50 and 500 lbs."""
    state = run_page({})
    assert (state["min"], state["max"]) == ("50", "500")


def test_reload_in_kg_uses_kg_limits():
    """A reload with kg saved sets the limits to 23 and 227 kg."""
    state = run_page({"unit": "kg"})
    assert (state["min"], state["max"]) == (str(MIN_KG), str(MAX_KG))


def test_toggle_to_kg_uses_kg_limits():
    """Switching from lbs to kg moves the limits to 23 and 227 kg."""
    state = run_page({}, clicks=["kg"])
    assert (state["min"], state["max"]) == (str(MIN_KG), str(MAX_KG))


def test_toggle_back_to_lbs_restores_limits():
    """Switching from kg back to lbs restores the 50 and 500 lbs limits."""
    state = run_page({"unit": "kg"}, clicks=["lbs"])
    assert (state["min"], state["max"]) == ("50", "500")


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


def test_restored_kg_value_is_not_converted_again():
    """A kg value restored by Firefox on reload is kept, not divided again."""
    state = run_page({"unit": "kg"}, restored=DEFAULT_KG)
    assert state["value"] == str(DEFAULT_KG)
    assert state["display"] == "kg"


def test_typed_kg_value_survives_reload():
    """A typed kg value restored on reload stays as typed."""
    state = run_page({"unit": "kg"}, restored=90)
    assert state["value"] == "90"
    assert state["display"] == "kg"
