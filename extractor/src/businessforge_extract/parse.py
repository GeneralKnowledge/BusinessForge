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
    # Subtypes used by the supported categories; publishers often give only these.
    "EntertainmentBusiness",
    "SportsActivityLocation",
    "ExerciseGym",
    "DaySpa",
    "NailSalon",
    "TattooParlor",
    "HealthClub",
    "Electrician",
    "Plumber",
    "Locksmith",
    "RoofingContractor",
    "HousePainter",
    "GeneralContractor",
    "HVACBusiness",
    "MovingCompany",
    "AutoRepair",
    "AccountingService",
    "LegalService",
    "Attorney",
    "Notary",
    "FinancialService",
    "InsuranceAgency",
    "RealEstateAgent",
    "TravelAgency",
    "AnimalShelter",
    "ChildCare",
    "DryCleaningOrLaundry",
    "EmploymentAgency",
    "Restaurant",
    "CafeOrCoffeeShop",
    "LodgingBusiness",
    "BedAndBreakfast",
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
    anchors: list[tuple[str, str]] = field(default_factory=list)  # (href, link text)
    text: str = ""  # the page as a reader sees it, one block per line


_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)""", re.I)


def decode(body: bytes, content_type: str = "") -> str:
    """Page bytes as text: the HTTP charset, then a <meta> charset, then UTF-8, then cp1252."""
    names = []
    m = re.search(r"charset\s*=\s*[\"']?([A-Za-z0-9_.:-]+)", content_type or "", re.I)
    if m:
        names.append(m.group(1))
    m = _META_CHARSET.search(body[:4096])
    if m:
        names.append(m.group(1).decode("ascii", "ignore"))
    for name in names:
        try:
            return body.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("cp1252", "replace")


_HIDDEN = {"script", "style", "noscript", "template", "svg", "iframe"}
_BLOCKS = {
    "p", "div", "section", "article", "li", "ul", "ol", "tr", "td", "th", "table", "br",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "footer", "nav", "main", "aside", "dt", "dd",
}


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.facts = PageFacts()
        self._in_title = False
        self._in_jsonld = False
        self._buf: list[str] = []
        self._hidden = 0
        self._text: list[str] = []
        self._anchor: list[str] | None = None
        self._anchor_href = ""

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in _HIDDEN:
            self._hidden += 1
        if tag in _BLOCKS:
            self._text.append("\n")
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
            self._anchor, self._anchor_href = [a.get("aria-label", "")], a["href"]
        elif tag == "link" and "icon" in a.get("rel", "").lower() and a.get("href"):
            self.facts.icons.append(a["href"])

    def handle_data(self, data):
        if self._in_title or self._in_jsonld:
            self._buf.append(data)
        elif not self._hidden:
            self._text.append(data)
            if self._anchor is not None:
                self._anchor.append(data)

    def close(self):
        super().close()
        lines = (" ".join(line.split()) for line in "".join(self._text).splitlines())
        self.facts.text = "\n".join(line for line in lines if line)

    def handle_endtag(self, tag):
        if tag in _HIDDEN and self._hidden:
            self._hidden -= 1
        if tag in _BLOCKS:
            self._text.append("\n")
        if tag == "a" and self._anchor is not None:
            self.facts.anchors.append((self._anchor_href, " ".join(" ".join(self._anchor).split())))
            self._anchor = None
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
                    self.facts.jsonld.append(item)


def read_page(html: str) -> PageFacts:
    c = _Collector()
    c.feed(html)
    c.close()
    return c.facts


def schema_type(t) -> str | None:
    """`LocalBusiness` from `LocalBusiness`, `schema:LocalBusiness` or `https://schema.org/LocalBusiness`."""
    if not isinstance(t, str):
        return None
    t = t.strip()
    for prefix in ("https://schema.org/", "http://schema.org/", "schema:"):
        if t.startswith(prefix):
            return t[len(prefix):]
    return t


def _flatten(items: list) -> list[dict]:
    """Every dict, including those inside nested @graph arrays."""
    out: list[dict] = []
    for item in items:
        if isinstance(item, dict):
            out.append(item)
            graph = item.get("@graph")
            if isinstance(graph, list):
                out.extend(_flatten(graph))
    return out


def business_entities(facts: PageFacts) -> list[dict]:
    """Every JSON-LD item whose @type is a business type, in page order."""
    found = []
    for item in _flatten(facts.jsonld):
        types = item.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(schema_type(t) in BUSINESS_TYPES for t in types):
            found.append(item)
    return found


def business_entity(facts: PageFacts) -> dict | None:
    """The business the page is about: the entity with the most details when several are present."""
    found = business_entities(facts)
    if not found:
        return None
    return max(found, key=lambda e: sum(1 for k in ("name", "telephone", "address", "email", "openingHours", "openingHoursSpecification") if e.get(k)))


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
                name = (schema_type(d) or "").rsplit("/", 1)[-1].lower()
                if name in DAYS:
                    out.append({"day": name, "opens": opens[:5], "closes": closes[:5]})
    hours = entity.get("openingHours")
    for line in hours if isinstance(hours, list) else [hours]:
        if not isinstance(line, str):
            continue
        # "Mo-Fr 09:00-17:00", "Mo,We,Fr 09:00-17:00", "Mo-Tu,Sa 10:00-16:00"
        m = re.fullmatch(r"\s*([A-Za-z,\- ]+?)\s+(\d\d:\d\d)-(\d\d:\d\d)\s*", line)
        if not m:
            continue
        for token in m[1].replace(" ", "").split(","):
            first_abbr, _, last_abbr = token.partition("-")
            first = _DAY_ABBR.get(first_abbr.lower())
            last = _DAY_ABBR.get((last_abbr or first_abbr).lower())
            if not first or not last:
                continue
            i, j = DAYS.index(first), DAYS.index(last)
            span = DAYS[i : j + 1] if i <= j else DAYS[i:] + DAYS[: j + 1]
            out.extend({"day": d, "opens": m[2], "closes": m[3]} for d in span)
    return out
