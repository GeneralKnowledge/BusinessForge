"""Reads what a page already structures. No guessing: anything not found stays empty."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

BUSINESS_TYPES = {
    "LocalBusiness",
    "Organization",
    "SportsActivityLocation",
    "SportsClub",
    "HealthAndBeautyBusiness",
    "BeautySalon",
    "HairSalon",
    "HomeAndConstructionBusiness",
    "ProfessionalService",
    "Store",
}

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAY_ABBR = {d[:2]: d for d in DAYS}


@dataclass
class PageFacts:
    title: str | None = None
    meta: dict[str, str] = field(default_factory=dict)
    jsonld: list[dict] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    icons: list[str] = field(default_factory=list)


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.facts = PageFacts()
        self._in_title = False
        self._in_jsonld = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title, self._buf = True, []
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and "content" in a:
                self.facts.meta.setdefault(key, a["content"].strip())
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_jsonld, self._buf = True, []
        elif tag == "a" and a.get("href"):
            self.facts.links.append(a["href"])
        elif tag == "link" and "icon" in a.get("rel", "").lower() and a.get("href"):
            self.facts.icons.append(a["href"])

    def handle_data(self, data):
        if self._in_title or self._in_jsonld:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title = False
            self.facts.title = " ".join("".join(self._buf).split()) or None
        elif tag == "script" and self._in_jsonld:
            self._in_jsonld = False
            try:
                data = json.loads("".join(self._buf))
            except json.JSONDecodeError:
                return
            for item in data if isinstance(data, list) else [data]:
                if isinstance(item, dict):
                    graph = item.get("@graph")
                    if isinstance(graph, list):
                        self.facts.jsonld.extend(x for x in graph if isinstance(x, dict))
                    else:
                        self.facts.jsonld.append(item)


def read_page(html: str) -> PageFacts:
    c = _Collector()
    c.feed(html)
    c.close()
    return c.facts


def business_entity(facts: PageFacts) -> dict | None:
    """The first JSON-LD item whose @type is a business type."""
    for item in facts.jsonld:
        types = item.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(t in BUSINESS_TYPES for t in types if isinstance(t, str)):
            return item
    return None


def hex_colour(value: str | None) -> str | None:
    """`#RRGGBB` from `#rgb` or `#rrggbb`, else None."""
    if not value:
        return None
    v = value.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.upper()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", v):
        return "#" + "".join(ch * 2 for ch in v[1:]).upper()
    return None


def address_text(addr) -> str | None:
    if isinstance(addr, str):
        return addr.strip() or None
    if isinstance(addr, dict):
        parts = [
            addr.get(k)
            for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode")
        ]
        text = ", ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
        return text or None
    return None


def opening_periods(entity: dict) -> list[dict]:
    """Periods from openingHoursSpecification or openingHours ("Mo-Fr 09:00-17:00")."""
    out: list[dict] = []
    specs = entity.get("openingHoursSpecification") or []
    for spec in specs if isinstance(specs, list) else [specs]:
        if not isinstance(spec, dict):
            continue
        days = spec.get("dayOfWeek")
        days = days if isinstance(days, list) else [days]
        opens, closes = spec.get("opens"), spec.get("closes")
        if not (isinstance(opens, str) and isinstance(closes, str)):
            continue
        for d in days:
            if isinstance(d, str):
                name = d.rsplit("/", 1)[-1].lower()
                if name in DAYS:
                    out.append({"day": name, "opens": opens[:5], "closes": closes[:5]})
    hours = entity.get("openingHours")
    for line in hours if isinstance(hours, list) else [hours]:
        if not isinstance(line, str):
            continue
        m = re.fullmatch(r"\s*([A-Za-z]{2})(?:-([A-Za-z]{2}))?\s+(\d\d:\d\d)-(\d\d:\d\d)\s*", line)
        if not m:
            continue
        first, last = _DAY_ABBR.get(m[1].lower()), _DAY_ABBR.get((m[2] or m[1]).lower())
        if not first or not last:
            continue
        i, j = DAYS.index(first), DAYS.index(last)
        span = DAYS[i : j + 1] if i <= j else DAYS[i:] + DAYS[: j + 1]
        out.extend({"day": d, "opens": m[3], "closes": m[4]} for d in span)
    return out
