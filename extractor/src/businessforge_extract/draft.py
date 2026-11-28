"""Builds a draft version-0 profile from parsed pages. Nothing in a draft is verified."""

from __future__ import annotations

import re
import urllib.parse

from .parse import PageFacts, address_text, business_entity, hex_colour, opening_periods

SCHEMA_ID = "business-profile/0"


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (s or "business")[:64].strip("-")


def _field(value, source: str, method: str, confidence: float | None = None) -> dict:
    f = {"value": value, "source": source, "method": method, "verified": False}
    if confidence is not None:
        f["confidence"] = confidence
    return f


def draft_profile(url: str, fetched: str, facts: PageFacts, category: str = "other") -> dict:
    """A draft profile from the home page. Values carry source `s1` (the home page)."""
    src = "s1"
    entity = business_entity(facts) or {}
    profile: dict = {
        "schema": SCHEMA_ID,
        "category": category,
        "sources": {src: {"url": url, "fetched": fetched}},
        "preview": {"status": "concept", "consent": "none"},
    }

    if isinstance(entity.get("name"), str) and entity["name"].strip():
        profile["name"] = _field(entity["name"].strip(), src, "jsonld", 0.95)
    elif facts.meta.get("og:site_name"):
        profile["name"] = _field(facts.meta["og:site_name"], src, "meta", 0.8)
    elif facts.title:
        profile["name"] = _field(facts.title, src, "html", 0.5)
    else:
        profile["name"] = _field("", src, "manual")  # fails validation until a person fills it
    profile["id"] = slug(profile["name"]["value"] or urllib.parse.urlsplit(url).hostname or "")

    description = entity.get("description") or facts.meta.get("og:description") or facts.meta.get("description")
    if isinstance(description, str) and description.strip():
        method = "jsonld" if entity.get("description") else "meta"
        profile["description"] = _field(description.strip()[:2000], src, method, 0.8)

    branding: dict = {}
    colour = hex_colour(facts.meta.get("theme-color"))
    if colour:
        branding["primary"] = _field(colour, src, "meta", 0.7)
    if branding:
        profile["branding"] = branding

    contact: dict = {}
    if isinstance(entity.get("telephone"), str) and entity["telephone"].strip():
        contact["phone"] = _field(entity["telephone"].strip(), src, "jsonld", 0.95)
    if isinstance(entity.get("email"), str) and "@" in entity["email"]:
        contact["email"] = _field(entity["email"].removeprefix("mailto:").strip(), src, "jsonld", 0.95)
    addr = address_text(entity.get("address"))
    if addr:
        contact["address"] = _field(addr, src, "jsonld", 0.9)
    same_as = entity.get("sameAs") or []
    social = [s for s in (same_as if isinstance(same_as, list) else [same_as]) if isinstance(s, str) and s.startswith("https://")]
    if social:
        contact["social"] = [_field(s, src, "jsonld", 0.9) for s in social]
    if contact:
        profile["contact"] = contact

    hours = opening_periods(entity)
    if hours:
        profile["hours"] = [_field(h, src, "jsonld", 0.9) for h in hours]

    return profile


def unverified_paths(profile: dict) -> list[str]:
    """Every value a person still has to check, by path, for the review list."""
    out: list[str] = []

    def walk(node, path: str) -> None:
        if isinstance(node, dict):
            if "verified" in node and "source" in node:
                if not node["verified"]:
                    out.append(path)
                return
            for k, v in node.items():
                if k not in ("sources", "preview"):
                    walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(profile, "")
    return out
