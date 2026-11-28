"""Builds a draft version-0 profile from parsed pages. Nothing in a draft is verified."""

from __future__ import annotations

import html
import re
import unicodedata
import urllib.parse

from .parse import PageFacts, address_text, business_entity, hex_colour, opening_periods

SCHEMA_ID = "business-profile/0"


def slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return (s or "business")[:64].strip("-")


def clean(value) -> str | None:
    """Text as a person reads it: HTML entities decoded (JSON-LD often carries
    `&amp;`), runs of whitespace and line breaks made single spaces."""
    if not isinstance(value, str):
        return None
    once = html.unescape(value)
    if "&" in once:  # some sites escape twice ("&amp;amp;")
        once = html.unescape(once)
    text = re.sub(r"\s+", " ", once).strip()
    return text or None


_TITLE_SEPARATORS = re.compile(r"\s+[|:\u2013\u2014-]\s+")


def title_name(title: str) -> str:
    """The business part of a page title: "Blue Sky Dental : Bathgate Dentists" -> "Blue Sky Dental"."""
    return _TITLE_SEPARATORS.split(title, maxsplit=1)[0].strip()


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

    if clean(entity.get("name")):
        profile["name"] = _field(clean(entity["name"]), src, "jsonld", 0.95)
    elif clean(facts.meta.get("og:site_name")):
        profile["name"] = _field(clean(facts.meta["og:site_name"]), src, "meta", 0.8)
    elif clean(facts.title):
        profile["name"] = _field(title_name(clean(facts.title)), src, "html", 0.5)
    else:
        profile["name"] = _field("", src, "manual")  # fails validation until a person fills it
    profile["id"] = slug(profile["name"]["value"] or urllib.parse.urlsplit(url).hostname or "")

    description = clean(entity.get("description")) or clean(facts.meta.get("og:description")) or clean(
        facts.meta.get("description"))
    if description:
        method = "jsonld" if clean(entity.get("description")) else "meta"
        profile["description"] = _field(description[:2000], src, method, 0.8)

    branding: dict = {}
    colour = hex_colour(facts.meta.get("theme-color"))
    if colour:
        branding["primary"] = _field(colour, src, "meta", 0.7)
    if branding:
        profile["branding"] = branding

    contact: dict = {}
    if clean(entity.get("telephone")):
        contact["phone"] = _field(clean(entity["telephone"]), src, "jsonld", 0.95)
    email = clean(entity.get("email"))
    if email and "@" in email:
        contact["email"] = _field(email.removeprefix("mailto:"), src, "jsonld", 0.95)
    addr = clean(address_text(entity.get("address")))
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


def add_source(profile: dict, url: str, fetched: str) -> str:
    """Registers a page under the next source id (s2, s3, ...) and returns the id."""
    sid = f"s{len(profile['sources']) + 1}"
    profile["sources"][sid] = {"url": url, "fetched": fetched}
    return sid


def add_page_facts(profile: dict, sid: str, facts: PageFacts) -> None:
    """Fills gaps from another page's structured data and links. Never overwrites."""
    from .discover import contact_links

    entity = business_entity(facts) or {}
    if "hours" not in profile:
        hours = opening_periods(entity)
        if hours:
            profile["hours"] = [_field(h, sid, "jsonld", 0.9) for h in hours]
    contact = profile.setdefault("contact", {})
    if "phone" not in contact and clean(entity.get("telephone")):
        contact["phone"] = _field(clean(entity["telephone"]), sid, "jsonld", 0.95)
    if "address" not in contact and clean(address_text(entity.get("address"))):
        contact["address"] = _field(clean(address_text(entity["address"])), sid, "jsonld", 0.9)
    email = clean(entity.get("email"))
    if "email" not in contact and email and "@" in email:
        contact["email"] = _field(email.removeprefix("mailto:"), sid, "jsonld", 0.95)
    links = contact_links(facts)
    if "phone" not in contact and "phone" in links:
        contact["phone"] = _field(links["phone"], sid, "html", 0.8)
    if "email" not in contact and "email" in links:
        contact["email"] = _field(links["email"], sid, "html", 0.8)
    if "phone" not in contact:
        from .discover import phone_in_text

        number = phone_in_text(facts.text)
        if number:
            contact["phone"] = _field(number, sid, "html", 0.6)
    if not contact:
        del profile["contact"]


def add_booking(profile: dict, sid: str, url: str) -> None:
    """The first booking-provider link found becomes the book action (a person verifies it)."""
    actions = profile.setdefault("actions", {})
    if "book" not in actions:
        actions["book"] = {"kind": "link", "value": url, "source": sid, "method": "html", "verified": False}


def add_reading(profile: dict, reading) -> list[str]:
    """Merges checked model output (llm.Reading). Values found earlier (structured data,
    links) are kept; where the page text gives something different, the difference is
    returned as a note for the reviewer rather than dropped silently."""
    notes: list[str] = []
    if reading.services:
        services = profile.setdefault("services", [])
        for s in reading.services:
            svc = {"name": _field(s["name"], s["source"], "llm", 0.7)}
            if "price" in s:
                svc["price"] = _field(s["price"], s["source"], "llm", 0.7)
            if "duration_minutes" in s:
                svc["duration_minutes"] = _field(s["duration_minutes"], s["source"], "llm", 0.6)
            if "notes" in s:
                svc["notes"] = _field(s["notes"], s["source"], "llm", 0.6)
            services.append(svc)
    if reading.hours and "hours" not in profile:
        profile["hours"] = [
            _field({k: h[k] for k in ("day", "opens", "closes")}, h["source"], "llm", 0.7) for h in reading.hours
        ]
    contact = profile.setdefault("contact", {})
    for c in reading.contact:
        value = c["value"].removeprefix("mailto:") if c["kind"] == "email" else c["value"]
        if c["kind"] not in contact:
            contact[c["kind"]] = _field(value, c["source"], "llm", 0.7)
        elif _comparable(contact[c["kind"]]["value"]) != _comparable(value):
            kept = contact[c["kind"]]
            notes.append(f"check {c['kind']}: kept {kept['value']!r} ({kept['source']}, {kept['method']}), "
                         f"but page text on {c['source']} says {value!r}")
    if not contact:
        del profile["contact"]
    return notes


def _comparable(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold().replace("united kingdom", "").replace("scotland", ""))
