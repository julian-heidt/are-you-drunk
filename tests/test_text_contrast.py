"""Text colours reach 4.5:1 in each theme and mode, read from the CSS variables.

The check reads style.css and composites each text token over the background,
surface and result card of the same theme and mode. It is a static check, so it
cannot see gradients or noise. The pixel check in the PR description covers that.
"""

import re
from pathlib import Path

import pytest

CSS = Path(__file__).resolve().parents[1] / "app" / "static" / "css" / "style.css"
MODES = [
    ("blueprint", "dark"),
    ("blueprint", "light"),
    ("forest", "dark"),
    ("forest", "light"),
]
TEXT_TOKENS = ["--text", "--text-dim", "--text-muted", "--accent-text"]
NEED = 4.5


def declarations(theme, mode):
    """Return the custom properties of one theme and mode block, with var() resolved."""
    raw = {}
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS.read_text()):
        if f'[data-theme="{theme}"][data-mode="{mode}"]' in selector:
            raw.update(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body))
    return {name: value.strip() for name, value in raw.items()}


def resolve(name, decls):
    """Follow var(--x) references until a plain colour value is reached."""
    value = decls[name]
    match = re.fullmatch(r"var\((--[\w-]+)\)", value)
    return resolve(match.group(1), decls) if match else value


def rgba(value):
    """Parse a #rrggbb or rgb()/rgba() value into (r, g, b, alpha)."""
    if value.startswith("#"):
        return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    parts = [
        float(part)
        for part in re.fullmatch(r"rgba?\((.*)\)", value).group(1).split(",")
    ]
    return tuple(parts) if len(parts) == 4 else tuple(parts) + (1.0,)


def over(top, bottom):
    """Composite a colour with alpha over an opaque colour."""
    alpha = top[3]
    return tuple(alpha * top[i] + (1 - alpha) * bottom[i] for i in range(3))


def luminance(rgb):
    """WCAG relative luminance of an opaque colour."""
    linear = []
    for channel in rgb:
        value = channel / 255
        linear.append(
            value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first, second):
    """WCAG contrast ratio of two opaque colours."""
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def surfaces(decls):
    """The opaque backgrounds the text sits on: page, selected surface and result card."""
    page = rgba(resolve("--bg", decls))[:3]
    surface = rgba(resolve("--surface", decls))[:3]
    card = over(rgba(resolve("--card", decls)), page + (1.0,))
    return {"--bg": page, "--surface": surface, "--card": card}


# Which background each token sits on in the page: plain text on the page and card,
# the accent text also on the selected surface of the unit and sex buttons.
ON = {
    "--text": ["--bg", "--card"],
    "--text-dim": ["--bg", "--card"],
    "--text-muted": ["--bg", "--card"],
    "--accent-text": ["--bg", "--card", "--surface"],
}


@pytest.mark.parametrize("theme,mode", MODES, ids=[f"{t}-{m}" for t, m in MODES])
def test_text_reaches_4_5_in_mode(theme, mode):
    """Every text token reaches 4.5:1 where it sits in that theme and mode.

    When this fails, raise the colour of the named token in style.css for this theme
    and mode, as the text-muted and text-dim lines already do. Do not lower the bar.
    """
    decls = declarations(theme, mode)
    backgrounds = surfaces(decls)
    failures = []
    for token in TEXT_TOKENS:
        if token not in decls:
            failures.append(f"{token} is not set")
            continue
        for name in ON[token]:
            background = backgrounds[name]
            ratio = contrast(
                over(rgba(resolve(token, decls)), background + (1.0,)), background
            )
            if ratio < NEED:
                failures.append(f"{token} on {name} is {ratio:.2f}:1")
    assert not failures, (
        f"{theme} {mode}: " + "; ".join(failures) + ". Raise the token in style.css."
    )


def bare_accent_text_lines():
    """Return the CSS lines that set a text colour to var(--accent)."""
    return [
        f"{number}: {line.strip()}"
        for number, line in enumerate(CSS.read_text().splitlines(), start=1)
        if re.search(r"(?<![-\w])color\s*:\s*var\(--accent\)\s*;", line)
    ]


def test_no_text_colour_is_bare_accent():
    """No text colour is var(--accent); use var(--accent-text) for text.

    --accent is a fill and outline colour. As text it reaches only about 3.8:1 on the
    light surfaces, so a text rule must use --accent-text. Border-color and
    background are not text and are not matched.
    """
    lines = bare_accent_text_lines()
    assert not lines, (
        "text set to var(--accent) in style.css: "
        + "; ".join(lines)
        + ". Change it to var(--accent-text), which is tuned for text."
    )


def focused_number_colour(theme, mode):
    """Return the resolved colour of the focused number input in one theme and mode."""
    decls = declarations(theme, mode)
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS.read_text()):
        if selector.strip() == ".gauge-number-input:focus-visible":
            match = re.search(r"(?<![-\w])color\s*:\s*([^;]+);", body)
            assert match, "focused number input sets no text colour"
            value = match.group(1).strip()
            token = re.fullmatch(r"var\((--[\w-]+)\)", value)
            return resolve(token.group(1), decls) if token else value
    raise AssertionError("no .gauge-number-input:focus-visible rule in style.css")


@pytest.mark.parametrize("theme,mode", MODES, ids=[f"{t}-{m}" for t, m in MODES])
def test_focused_number_reaches_4_5(theme, mode):
    """The focused weight, age and drinks value reaches 4.5:1 on the page and card."""
    backgrounds = surfaces(declarations(theme, mode))
    colour = rgba(focused_number_colour(theme, mode))
    failures = []
    for name in ["--bg", "--card"]:
        background = backgrounds[name]
        ratio = contrast(over(colour, background + (1.0,)), background)
        if ratio < NEED:
            failures.append(f"focused number on {name} is {ratio:.2f}:1")
    assert not failures, (
        f"{theme} {mode}: " + "; ".join(failures) + ". Set it to var(--accent-text)."
    )
