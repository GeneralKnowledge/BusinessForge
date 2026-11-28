"""The look of a Shopify storefront, as design tokens.

Online Store 2.0 themes (Dawn and its family) write their settings into the home
page as CSS variables: colour schemes as `R,G,B`, the heading and body font
families, and corner radii. Only those tokens are read, from the page already
fetched: no theme code, no font files. A token that isn't there stays empty.
"""

from __future__ import annotations

import json
import re

from .draft import _field

_THEME = re.compile(r"Shopify\.theme\s*=\s*(\{[^;]*?\})\s*;")
_VAR = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;{}]+);")
_RGB = re.compile(r"^\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*$")
_PX = re.compile(r"^\s*(\d+(?:\.\d+)?)px\s*$")

ROUNDED_FAMILIES = {"nunito", "quicksand", "varela round", "m plus rounded 1c", "comfortaa", "baloo 2"}

# Newer Dawn names first, then the older `--color-base-*` ones.
COLOUR_TOKENS = {
    "background": ["--color-background", "--color-base-background-1"],
    "text": ["--color-foreground", "--color-base-text"],
    "primary": ["--color-button", "--color-base-accent-1"],
    "accent": ["--color-link", "--color-base-outline-button-labels", "--color-base-accent-2"],
}


def css_variables(html: str) -> dict[str, str]:
    """The first value each CSS variable is given in the page's inline styles: the
    `:root` block and the first colour scheme come first in these themes."""
    out: dict[str, str] = {}
    for style in re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I):
        for name, value in _VAR.findall(style):
            out.setdefault(name, value.strip())
    return out


def _hex(value: str | None) -> str | None:
    m = _RGB.match(value or "")
    if not m:
        return None
    parts = [int(x) for x in m.groups()]
    if any(p > 255 for p in parts):
        return None
    return "#" + "".join(f"{p:02X}" for p in parts)


def font(value: str | None) -> dict | None:
    """`Assistant, sans-serif` -> {"family": "Assistant", "style": "sans"}."""
    if not value:
        return None
    names = [n.strip().strip("\"'") for n in value.split(",") if n.strip()]
    if not names or not names[0] or len(names[0]) > 80:
        return None
    family = names[0]
    generic = {n.lower() for n in names[1:]}
    if family.lower() in ROUNDED_FAMILIES:
        style = "rounded"
    elif "monospace" in generic:
        style = "mono"
    elif "serif" in generic:
        style = "serif"
    else:
        style = "sans"
    return {"family": family, "style": style}


def theme_name(html: str) -> str | None:
    m = _THEME.search(html)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None
    name = data.get("schema_name") or data.get("name")
    version = data.get("schema_version")
    if not isinstance(name, str) or not name.strip():
        return None
    text = f"{name.strip()} {version}" if isinstance(version, str) and version else name.strip()
    return text[:120]


def add_theme(profile: dict, source: str, html: str) -> list[str]:
    """Fills branding gaps from the page's theme tokens. Never overwrites. Returns
    the branding keys it filled."""
    tokens = css_variables(html)
    branding = profile.setdefault("branding", {})
    filled: list[str] = []

    def put(key: str, value) -> None:
        if value is not None and key not in branding:
            branding[key] = _field(value, source, "css", 0.8)
            filled.append(key)

    for key, names in COLOUR_TOKENS.items():
        put(key, next((h for h in (_hex(tokens.get(n)) for n in names) if h), None))
    put("heading_font", font(tokens.get("--font-heading-family")))
    put("body_font", font(tokens.get("--font-body-family")))
    radius = _PX.match(tokens.get("--buttons-radius", ""))
    if radius:
        points = round(float(radius.group(1)))
        put("corner_radius", points if points <= 64 else None)
    put("theme", theme_name(html))
    if not branding:
        del profile["branding"]
    return filled
