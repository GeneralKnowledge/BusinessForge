"""Which of a site's own pages to read next, and what its links already say.

Only links on the business's own site are followed (the fetcher refuses anything
else). Links to booking providers are recorded, never fetched: the preview opens
them, and a person verifies them.
"""

from __future__ import annotations

import re
import urllib.parse

from .parse import PageFacts

# Words in a link's path or text that point at what the preview needs.
_TOPICS = {
    "services": ("service", "treatment", "menu", "price", "pricing", "tariff", "fees", "rates", "cost",
                 "membership", "join", "classes", "timetable", "lesson", "riding", "livery", "hair",
                 "beauty", "dental", "food", "drink"),
    "hours": ("opening", "hours", "times", "contact", "find-us", "find us", "visit", "location"),
    "booking": ("book", "appointment", "reserve", "reservation"),
    "about": ("about", "team", "staff"),
}
_SKIP = re.compile(r"\.(pdf|jpe?g|png|gif|webp|svg|zip|docx?|xlsx?|mp4|mp3)$", re.I)
_SKIP_WORDS = ("privacy", "cookie", "terms", "login", "account", "cart", "basket", "checkout", "wp-admin",
               "feed", "tag/", "category/", "author/", "blog/", "join-our-team", "join our team", "careers",
               "vacanc", "jobs", "recruit")

# Booking and ordering providers small businesses use. A link to one of these is the
# business's booking page, not a page to fetch.
BOOKING_PROVIDERS = {
    "fresha.com": "Fresha",
    "booksy.com": "Booksy",
    "treatwell.co.uk": "Treatwell",
    "phorest.com": "Phorest",
    "phorest.me": "Phorest",
    "gettimely.com": "Timely",
    "setmore.com": "Setmore",
    "simplybook.me": "SimplyBook.me",
    "simplybook.it": "SimplyBook.me",
    "calendly.com": "Calendly",
    "squareup.com": "Square Appointments",
    "square.site": "Square",
    "mindbodyonline.com": "Mindbody",
    "glofox.com": "Glofox",
    "teamup.com": "TeamUp",
    "gymcatch.com": "Gymcatch",
    "acuityscheduling.com": "Acuity",
    "bookwhen.com": "Bookwhen",
    "opentable.co.uk": "OpenTable",
    "opentable.com": "OpenTable",
    "resdiary.com": "ResDiary",
    "designmynight.com": "DesignMyNight",
    "sevenrooms.com": "SevenRooms",
    "dentally.co": "Dentally",
    "pabau.com": "Pabau",
    "salonized.com": "Salonized",
    "shedul.com": "Fresha",
}


def _bare(host: str) -> str:
    return host.lower().removeprefix("www.")


def _provider(host: str) -> str | None:
    host = _bare(host)
    for domain, name in BOOKING_PROVIDERS.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def pick_pages(base_url: str, facts: PageFacts, limit: int = 8) -> list[tuple[str, str]]:
    """Same-site pages worth reading, best first, as (url, topic)."""
    site = _bare(urllib.parse.urlsplit(base_url).hostname or "")
    scored: dict[str, tuple[int, str]] = {}
    for href, text in facts.anchors or [(h, "") for h in facts.links]:
        try:  # a malformed link (bad IPv6 host, bad port) is skipped, not fatal
            url = urllib.parse.urljoin(base_url, href.strip())
            parts = urllib.parse.urlsplit(url)
            host = parts.hostname or ""
        except ValueError:
            continue
        if parts.scheme not in ("http", "https") or _bare(host) != site:
            continue
        # One spelling per page: the home page's host (www or not) and no trailing slash,
        # so /a and www/a/ aren't read twice.
        home = urllib.parse.urlsplit(base_url)
        url = urllib.parse.urlunsplit(
            (home.scheme, home.netloc, (parts.path or "/").rstrip("/") or "/", parts.query, ""))
        path = parts.path.lower()
        if url.rstrip("/") == base_url.rstrip("/") or _SKIP.search(path):
            continue
        hay = f"{path} {text.lower()}"
        if any(w in hay for w in _SKIP_WORDS):
            continue
        best = (0, "")
        for rank, (topic, words) in enumerate(_TOPICS.items()):
            hits = sum(1 for w in words if w in hay)
            if hits:
                best = max(best, (hits * 10 + (len(_TOPICS) - rank), topic))
        if best[0] and best[0] > scored.get(url, (0, ""))[0]:
            scored[url] = best
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1][0], len(kv[0])))
    return [(url, topic) for url, (_, topic) in ranked[:limit]]


def booking_links(base_url: str, facts: PageFacts) -> list[tuple[str, str]]:
    """Links to a booking provider, as (https url, provider name), in page order."""
    out: list[tuple[str, str]] = []
    for href in facts.links:
        try:
            url = urllib.parse.urljoin(base_url, href.strip())
            parts = urllib.parse.urlsplit(url)
            host = parts.hostname
        except ValueError:
            continue
        if parts.scheme != "https" or not host:
            continue
        name = _provider(host)
        if name and url not in (u for u, _ in out):
            out.append((url, name))
    return out


def contact_links(facts: PageFacts) -> dict[str, str]:
    """The first tel: and mailto: link on the page, cleaned."""
    found: dict[str, str] = {}
    for href in facts.links:
        h = href.strip()
        low = h.lower()
        if low.startswith("tel:") and "phone" not in found:
            number = urllib.parse.unquote(h[4:]).strip()
            if 5 <= sum(c.isdigit() for c in number) <= 15 and all(c.isdigit() or c in "+-(). " for c in number):
                found["phone"] = number
        elif low.startswith("mailto:") and "email" not in found:
            addr = urllib.parse.unquote(h[7:]).split("?")[0].strip()
            if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", addr):
                found["email"] = addr
    return found


_UK_PHONE = re.compile(r"(?<![\d+])(?:\+44\s?\(?0?\)?\s?|0)(?:\d\s?){9,10}(?!\d)")


def phone_in_text(text: str) -> str | None:
    """The phone number a page's text gives, when it gives exactly one (UK formats)."""
    found: dict[str, str] = {}
    for m in _UK_PHONE.finditer(text):
        found.setdefault(re.sub(r"\D", "", m.group(0)).removeprefix("44").lstrip("0"), m.group(0).strip())
    return next(iter(found.values())) if len(found) == 1 else None
