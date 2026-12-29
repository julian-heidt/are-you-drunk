import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from main import app

APP = Path(__file__).resolve().parent.parent / "app"


class TagCollector(HTMLParser):
    """Collect every start tag on the page as (name, attributes)."""

    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


@pytest.fixture
def page_tags():
    app.config["TESTING"] = True
    html = app.test_client().get("/").get_data(as_text=True)
    collector = TagCollector()
    collector.feed(html)
    return collector.tags


def buttons_with_class(tags, css_class):
    return [
        attrs for name, attrs in tags if css_class in attrs.get("class", "").split()
    ]


def test_no_aria_checked_on_page(page_tags):
    """aria-checked is not allowed on buttons, so none remain."""
    assert all("aria-checked" not in attrs for _, attrs in page_tags)


def test_no_radio_role_on_page(page_tags):
    """Theme buttons are not radios, so no radio roles remain."""
    assert all(
        attrs.get("role") not in ("radio", "radiogroup") for _, attrs in page_tags
    )


@pytest.mark.parametrize("css_class", ["theme-btn", "unit-btn"])
def test_choice_buttons_have_aria_pressed(page_tags, css_class):
    """Each theme and unit button states pressed or not."""
    buttons = buttons_with_class(page_tags, css_class)
    assert len(buttons) == (3 if css_class == "theme-btn" else 2)
    assert all(b.get("aria-pressed") in ("true", "false") for b in buttons)


def test_exactly_one_theme_button_pressed(page_tags):
    """The default theme is the only pressed theme button."""
    states = [b["aria-pressed"] for b in buttons_with_class(page_tags, "theme-btn")]
    assert states == ["true", "false", "false"]


def test_high_contrast_theme_button_present(page_tags):
    """The third theme button is H, labelled High contrast theme."""
    buttons = buttons_with_class(page_tags, "theme-btn")
    contrast = [b for b in buttons if b.get("data-theme") == "contrast"]
    assert len(contrast) == 1
    assert contrast[0]["aria-label"] == "High contrast theme"
    assert contrast[0]["aria-pressed"] == "false"


def test_mode_toggle_is_pressed_button(page_tags):
    """Mode toggle is a pressed button labelled with its state."""
    mode = next(a for _, a in page_tags if a.get("id") == "mode-toggle")
    assert mode["aria-pressed"] == "true"
    assert mode["aria-label"] == "Dark mode"


def test_one_h1_holds_the_site_title(page_tags):
    """The page has one h1, and it is the site title."""
    h1s = [a for name, a in page_tags if name == "h1"]
    assert len(h1s) == 1
    assert "site-title" in h1s[0].get("class", "")


def test_h1_title_text_is_unchanged():
    """The h1 keeps the old visible wording."""
    html = app.test_client().get("/").get_data(as_text=True)
    assert '<h1 class="site-title">Are You Drunk?</h1>' in html


@pytest.mark.parametrize("css_class", ["theme-btn", "unit-btn"])
def test_choice_buttons_min_24px(css_class):
    """Theme and unit buttons are at least 24 CSS px square."""
    css = (APP / "static/css/style.css").read_text()
    block = re.search(r"\." + css_class + r" \{([^}]*)\}", css).group(1)
    assert re.search(r"min-width:\s*24px", block)
    assert re.search(r"min-height:\s*24px", block)


def test_script_uses_aria_pressed_only():
    """script.js writes aria-pressed and never aria-checked."""
    js = (APP / "static/js/script.js").read_text()
    assert "aria-checked" not in js
    assert js.count('setAttribute("aria-pressed"') == 5
