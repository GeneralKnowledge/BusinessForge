"""Theme tokens from a made-up Dawn-style storefront."""

from businessforge_extract.theme import add_theme, font

PAGE = """<html><head>
<script>Shopify.theme = {"name":"Example copy","id":1,"schema_name":"Dawn","schema_version":"15.0.0","role":"main"};</script>
<style data-shopify>
  :root {
    --font-body-family: Assistant, sans-serif;
    --font-heading-family: "Playfair Display", serif;
    --buttons-radius: 6px;
  }
  :root, .color-scheme-1 {
    --color-background: 250,247,242;
    --color-foreground: 30,30,30;
    --color-button: 90,62,43;
  }
  .color-scheme-2 { --color-background: 0,0,0; }
</style></head><body></body></html>"""


def test_dawn_tokens_fill_branding():
    profile = {"branding": {"primary": {"value": "#112233", "source": "s1", "method": "meta", "verified": False}}}
    filled = add_theme(profile, "s1", PAGE)
    b = profile["branding"]
    assert b["primary"]["value"] == "#112233"  # never overwritten
    assert "primary" not in filled
    assert b["background"]["value"] == "#FAF7F2"  # the first scheme, not scheme 2
    assert b["text"]["value"] == "#1E1E1E"
    assert b["heading_font"]["value"] == {"family": "Playfair Display", "style": "serif"}
    assert b["body_font"]["value"] == {"family": "Assistant", "style": "sans"}
    assert b["corner_radius"]["value"] == 6
    assert b["theme"]["value"] == "Dawn 15.0.0"
    assert all(f["method"] == "css" and not f["verified"] for f in b.values() if f["method"] == "css")


def test_a_page_without_tokens_adds_nothing():
    profile = {}
    assert add_theme(profile, "s1", "<html><style>body{color:red}</style></html>") == []
    assert "branding" not in profile


def test_font_styles():
    assert font("Nunito, sans-serif")["style"] == "rounded"
    assert font("'Courier Prime', monospace")["style"] == "mono"
    assert font("") is None
