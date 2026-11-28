"""Products from a Shopify store's public product list.

A Shopify store answers `/products.json` with its published products. Only the
store's own address is used: the list, and the photos through the store's own
`/cdn/shop/...` path (Shopify serves the same files there as on its CDN), so every
request goes through `fetch.Site` and its rules (robots.txt, same site, budget,
delay, size cap). Nothing is verified. A price is kept only when the page names
the store's currency; the list itself doesn't.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal
import urllib.parse

from .currencies import CURRENCIES
from .draft import _field, add_source, clean
from .fetch import FetchRefused, Site

MAX_PRODUCTS = 24  # the profile allows 60; a preview grid needs far fewer
MAX_SHORT_TEXT = 120
MAX_LONG_TEXT = 2000
MAX_TAGS = 20
MAX_VARIANTS = 100
MAX_PHOTO_MISSES = 3
PHOTOS_PER_PRODUCT = 3  # the profile allows 6; three fill a product page
IMAGE_WIDTH = 600
# The preview reads PNG and JPEG only, so a photo is kept only when its bytes are one.
IMAGE_MAGIC = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}

# Where a storefront names its currency. A store can show converted prices (Shopify
# Markets), so `Shopify.currency` also gives a rate; the product list is in the
# store's own currency, which is the shown one only when that rate is 1.
_SHOPIFY_CURRENCY = re.compile(r'Shopify\.currency\s*=\s*(\{[^}]*\})')
_CURRENCY_SIGNALS = [
    re.compile(r'ShopifyAnalytics\.meta\s*=\s*\{.*?"currency"\s*:\s*"([A-Z]{3})"', re.S),
    re.compile(r'<meta[^>]+property=["\']og:price:currency["\'][^>]+content=["\']([A-Z]{3})["\']', re.I),
    re.compile(r'"priceCurrency"\s*:\s*"([A-Z]{3})"'),
]
_AMOUNT = re.compile(r"^\d+(\.\d{1,2})?$")
_CDN_PATH = re.compile(r"^/s/files/(?:\d+/)+(files|products)/([^/?#]+)$")


def looks_like_shopify(html: str) -> bool:
    return "cdn.shopify.com" in html or "Shopify.shop" in html or "/cdn/shop/" in html


def store_currency(html: str) -> tuple[str | None, str | None]:
    """The store's currency and, when there is none to use, why. Every signal on the
    page must agree, and a converted display (rate not 1) gives none."""
    found: set[str] = set()
    m = _SHOPIFY_CURRENCY.search(html)
    if m:
        try:
            block = json.loads(m.group(1))
        except ValueError:
            block = {}
        active, rate = block.get("active"), block.get("rate")
        if isinstance(active, str):
            if rate is not None and str(rate) not in ("1", "1.0", "1.00"):
                return None, f"the page shows prices converted to {active}; product prices left out"
            found.add(active)
    for signal in _CURRENCY_SIGNALS:
        found.update(signal.findall(html))
    found = {c for c in found if c in CURRENCIES}
    if not found:
        return None, "store currency not found on the page; product prices left out"
    if len(found) > 1:
        return None, f"the page names several currencies ({', '.join(sorted(found))}); product prices left out"
    return found.pop(), None


def own_image_url(src: str, store: str) -> str | None:
    """The store's own address for a photo the list gives on Shopify's CDN (or already
    on the store), at a preview width. None for anything else."""
    parts = urllib.parse.urlsplit(urllib.parse.urljoin(store, src))
    store_host = urllib.parse.urlsplit(store).hostname or ""
    if parts.hostname == "cdn.shopify.com":
        m = _CDN_PATH.match(parts.path)
        if not m:
            return None
        path = f"/cdn/shop/{m.group(1)}/{m.group(2)}"
    elif (parts.hostname or "").removeprefix("www.") == store_host.removeprefix("www.") and parts.path.startswith(
            "/cdn/shop/"):
        path = parts.path
    else:
        return None
    base = urllib.parse.urlsplit(store)
    return urllib.parse.urlunsplit((base.scheme, base.netloc, path, f"width={IMAGE_WIDTH}", ""))


def _amount(text) -> str | None:
    if not isinstance(text, str) or not _AMOUNT.match(text):
        return None
    whole, _, cents = text.partition(".")
    return f"{whole}.{(cents + '00')[:2]}"


def _cheapest(variants) -> str | None:
    """The lowest price it can be bought at: among options for sale when the store
    says which are, otherwise among all of them."""
    real = [v for v in variants if isinstance(v, dict)]
    for_sale = [v for v in real if v.get("available") is True]
    pool = for_sale or real
    amounts = [a for a in (_amount(v.get("price")) for v in pool) if a]
    return min(amounts, key=Decimal) if amounts else None


def _utc(stamp) -> str | None:
    """Shopify's `2026-11-20T10:00:00+00:00` (any offset) as RFC 3339 UTC."""
    if not isinstance(stamp, str):
        return None
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if when.tzinfo is None:
        return None  # no offset: the time zone would be a guess
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tags(tags) -> list[str]:
    if isinstance(tags, str):  # older stores give one comma-separated string
        tags = tags.split(",")
    if not isinstance(tags, list):
        return []
    out = []
    for t in tags:
        t = clean(t)
        if t and len(t) <= MAX_SHORT_TEXT and t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def _variants(variants, currency: str | None, source: str) -> list[dict]:
    """Each option as the store lists it. A lone "Default Title" is no option at all."""
    real = [v for v in variants if isinstance(v, dict)]
    if len(real) == 1 and clean(real[0].get("title")) in (None, "Default Title"):
        return []
    out = []
    for v in real[:MAX_VARIANTS]:
        name = clean(v.get("title"))
        if not name or len(name) > MAX_SHORT_TEXT:
            continue
        entry = {"name": _field(name, source, "feed", 0.9)}
        amount = _amount(v.get("price"))
        if amount and currency:
            entry["price"] = _field({"amount": amount, "currency": currency}, source, "feed", 0.9)
        if isinstance(v.get("available"), bool):
            entry["available"] = _field(v["available"], source, "feed", 0.9)
        out.append(entry)
    return out


def _text(body_html) -> str | None:
    if not isinstance(body_html, str):
        return None
    return clean(re.sub(r"<[^>]+>", " ", body_html))


def read_products(data, store: str, currency: str | None, list_source: str, limit: int = MAX_PRODUCTS,
                  photos: int = PHOTOS_PER_PRODUCT, currency_note: str | None = None):
    """Products (profile dicts, nothing verified) and the photo each wants, from a
    parsed `/products.json`. Returns (products, [(index, image url)], notes)."""
    notes: list[str] = []
    items = data.get("products") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [], [], ["products.json holds no product list"]
    if currency is None:
        notes.append(currency_note or "store currency not found on the page; product prices left out")
    products, images = [], []
    for item in items:
        if len(products) >= limit:
            notes.append(f"kept the first {limit} of {len(items)} products")
            break
        if not isinstance(item, dict):
            continue
        name = clean(item.get("title"))
        handle = item.get("handle")
        if not name or len(name) > MAX_SHORT_TEXT:
            continue
        p = {"name": _field(name, list_source, "feed", 0.9)}
        variants = item.get("variants") if isinstance(item.get("variants"), list) else []
        amount = _cheapest(variants)
        if amount and currency:
            p["price"] = _field({"amount": amount, "currency": currency}, list_source, "feed", 0.9)
        if isinstance(handle, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", handle):
            base = urllib.parse.urlsplit(store)
            if base.scheme == "https":
                p["url"] = _field(f"https://{base.netloc}/products/{handle}", list_source, "feed", 0.9)
        text = _text(item.get("body_html"))
        if text:
            p["description"] = _field(text[:MAX_LONG_TEXT], list_source, "feed", 0.8)
        flags = [v.get("available") for v in variants if isinstance(v, dict) and isinstance(v.get("available"), bool)]
        if flags:
            p["available"] = _field(any(flags), list_source, "feed", 0.9)
        kind = clean(item.get("product_type"))
        if kind and len(kind) <= MAX_SHORT_TEXT:
            p["product_type"] = _field(kind, list_source, "feed", 0.9)
        tags = _tags(item.get("tags"))
        if tags:
            p["tags"] = [_field(t, list_source, "feed", 0.9) for t in tags]
        options = _variants(variants, currency, list_source)
        if options:
            p["variants"] = options
        updated = _utc(item.get("updated_at"))
        if updated:
            p["updated"] = _field(updated, list_source, "feed", 0.9)
        pics = item.get("images") if isinstance(item.get("images"), list) else []
        srcs = [i["src"] for i in pics if isinstance(i, dict) and isinstance(i.get("src"), str)]
        for src in srcs[:photos]:
            own = own_image_url(src, store)
            if own:
                images.append((len(products), own))
            else:
                notes.append(f"photo not on the store's own address, left out: {name}")
        products.append(p)
    return products, images, notes


def add_shop(profile: dict, site: Site, store: str, home_html: str, limit: int = MAX_PRODUCTS,
             photos: int = PHOTOS_PER_PRODUCT):
    """Reads the store's product list and photos into `profile["products"]`. Returns
    (photos as {pack path: bytes}, notes). Any refusal is a note, never a crash."""
    if not looks_like_shopify(home_html):
        return {}, []
    list_url = urllib.parse.urljoin(store, f"/products.json?limit={limit}")
    try:
        page = site.get(list_url)
        data = json.loads(page.body.decode("utf-8"))
    except FetchRefused as e:
        return {}, [f"shop list not read: {e}"]
    except ValueError:
        return {}, [f"shop list not read: {list_url} is not JSON"]
    sid = add_source(profile, page.url, page.fetched)
    currency, why = store_currency(home_html)
    products, wanted, notes = read_products(data, store, currency, sid, limit, photos, why)
    found: dict[str, bytes] = {}
    misses = 0
    for i, url in wanted:
        if misses >= MAX_PHOTO_MISSES and not found:
            # The store's own photo address isn't answering the way the list's
            # addresses map to it; stop rather than spend the budget.
            notes.append(f"photos left out: the first {misses} photo addresses on the store didn't answer")
            break
        try:
            pic = site.get(url)
        except FetchRefused as e:
            misses += 1
            notes.append(f"photo not read: {e}")
            continue
        ext = next((e for magic, e in IMAGE_MAGIC.items() if pic.body.startswith(magic)), None)
        if not ext:
            notes.append(f"photo not read: {url}: not a PNG or JPEG ({pic.content_type or 'no type'})")
            continue
        shots = products[i].setdefault("images", [])
        path = f"images/products/{i + 1}-{len(shots) + 1}.{ext}"
        found[path] = pic.body
        pid = add_source(profile, pic.url, pic.fetched)
        shots.append(_field(path, pid, "feed", 0.9))
    if products:
        profile["products"] = products
    return found, notes
