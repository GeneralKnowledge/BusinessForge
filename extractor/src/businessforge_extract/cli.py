"""businessforge-extract <url> --out <pack dir> [--llm]

Reads the home page and up to --pages of the site's own pages about services,
prices, hours and booking, and writes <pack>/profile.json (a draft, nothing
verified), <pack>/review.txt (every value a person must check, plus conflicts and
anything dropped) and <pack>/pages/ (the text that was read, for the reviewer).
With --llm, a language model reads services, prices and hours from page text;
each value it gives must quote the page it cites, or it is dropped. --llm SENDS
the text of the pages read, and their addresses without query or fragment, to
Anthropic's API (a hosted service): use it only on public business pages.
Packs of real businesses belong in the project's files, never in this repository.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import urllib.parse
from pathlib import Path

from .discover import booking_links, pick_pages
from .draft import add_booking, add_page_facts, add_reading, add_source, draft_profile, unverified_paths
from .fetch import DEFAULT_DELAY_SECONDS, DEFAULT_PAGE_BUDGET, FetchRefused, Site
from .parse import decode, read_page
from .theme import add_theme
from .shop import MAX_PRODUCTS, PHOTOS_PER_PRODUCT, add_shop

CATEGORIES = ["riding_school", "hair_and_beauty", "trades", "professional_services", "shop", "other"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="businessforge-extract", description=__doc__.split("\n\n")[0])
    ap.add_argument("url", help="the business's home page, https")
    ap.add_argument("--out", required=True, type=Path, help="pack directory to write")
    ap.add_argument("--category", choices=CATEGORIES, default="other")
    ap.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS, help="seconds between requests")
    ap.add_argument("--pages", type=int, default=8, help="most same-site pages to read after the home page")
    ap.add_argument("--products", type=int, default=MAX_PRODUCTS,
                    help="most products (and photos) to read from a Shopify store's product list; 0 skips it")
    ap.add_argument("--llm", action="store_true", help="read services, prices and hours with a language model; sends the pages' text to Anthropic's API")
    ap.add_argument("--model", default=None, help="model for --llm (default: the extractor's choice)")
    ap.add_argument("--answer", type=Path, default=None,
                    help="use a model answer saved as JSON (the --llm schema) instead of calling the API; "
                         "it goes through the same checks")
    args = ap.parse_args(argv)

    site = Site(root=args.url, delay=args.delay, page_budget=DEFAULT_PAGE_BUDGET)
    try:
        home = site.get(args.url)
    except FetchRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"couldn't fetch {args.url}: {e}", file=sys.stderr)
        return 1

    notes: list[str] = []
    home_facts = read_page(decode(home.body, home.content_type))
    profile = draft_profile(home.url, home.fetched, home_facts, args.category)
    add_page_facts(profile, "s1", home_facts)  # tel:/mailto: links and text phone on the home page too
    add_theme(profile, "s1", decode(home.body, home.content_type))  # a Shopify theme's colours, fonts, corners
    texts = {"s1": (home.url, home_facts.text)}
    read = [("s1", home.url, home_facts)]

    for url, topic in pick_pages(home.url, home_facts, limit=args.pages):
        try:
            page = site.get(url)
        except FetchRefused as e:
            notes.append(f"not read ({topic}): {url}: {e}")
            continue
        if "html" not in page.content_type.lower() and page.content_type:
            notes.append(f"not read ({topic}): {url}: {page.content_type}")
            continue
        if any(_same_page(page.url, u) for _, u, _ in read):
            continue
        sid = add_source(profile, page.url, page.fetched)
        facts = read_page(decode(page.body, page.content_type))
        add_page_facts(profile, sid, facts)
        texts[sid] = (page.url, facts.text)
        read.append((sid, page.url, facts))

    photos: dict[str, bytes] = {}
    if args.products > 0:
        limit = min(args.products, MAX_PRODUCTS)
        site.page_budget += limit * PHOTOS_PER_PRODUCT + 1  # the list and its photos, on top of the pages
        photos, shop_notes = add_shop(profile, site, home.url, decode(home.body, home.content_type), limit)
        notes += shop_notes

    for sid, url, facts in read:
        for link, provider in booking_links(url, facts):
            add_booking(profile, sid, link)
            notes.append(f"booking provider: {provider} ({link}, linked from {sid})")

    if args.llm or args.answer:
        from . import llm

        try:
            if args.answer:
                answer = json.loads(args.answer.read_text(encoding="utf-8"))
                notes.append(f"model answer read from {args.answer.name}, not from the API")
            else:
                answer = llm.ask(texts, args.category, model=args.model or llm.DEFAULT_MODEL)
        except Exception as e:  # the draft without the model is still useful
            notes.append(f"language model step failed: {type(e).__name__}: {e}")
        else:
            reading = llm.check(answer, texts)
            notes += add_reading(profile, reading)
            notes += [f"conflict: {c}" for c in llm.conflicts(reading.services)]
            notes += [f"dropped: {d}" for d in reading.dropped]
            _, cut = llm.prompt(texts, args.category)
            notes += [f"cut to {llm.MAX_PAGE_CHARS} characters for the model: {sid}" for sid in cut]

    review = unverified_paths(profile)
    body = "".join(f"{p}\n" for p in review)
    if notes:
        body += "\n# notes\n" + "".join(f"{n}\n" for n in notes)
    try:
        write_pack(args.out, profile, body, texts, photos)
    except FileExistsError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"wrote {args.out / 'profile.json'}; {len(texts)} pages read, {len(review)} values to review")
    return 0


PACK_FILES = {"profile.json", "review.txt", "pages", "images"}


def write_pack(out: Path, profile: dict, review: str, texts: dict[str, tuple[str, str]],
               files: dict[str, bytes] | None = None) -> None:
    """Writes the whole pack to a new folder, then swaps it in (`_swap_in`), so a pack
    never mixes evidence from two runs. An existing folder is replaced only if it holds a pack and
    nothing else."""
    if out.exists() and (not out.is_dir() or not {p.name for p in out.iterdir()} <= PACK_FILES):
        raise FileExistsError(f"{out} exists and isn't a pack; choose another --out")
    out.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix=f".{out.name}.", dir=out.parent))
    try:
        (fresh / "pages").mkdir()
        for sid, (url, text) in texts.items():
            (fresh / "pages" / f"{sid}.txt").write_text(f"{url}\n\n{text}\n", encoding="utf-8")
        (fresh / "profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (fresh / "review.txt").write_text(review, encoding="utf-8")
        for rel, data in (files or {}).items():
            target = fresh / rel
            if not rel.startswith("images/") or ".." in Path(rel).parts:
                raise ValueError(f"pack file outside images/: {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    except BaseException:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    _swap_in(fresh, out)


def _swap_in(fresh: Path, out: Path) -> None:
    """Puts the finished pack at `out`. Two renames, not one atomic exchange: if the
    second fails, the old pack is put back, so `out` holds the old pack or the new one,
    never neither. (A crash between the renames leaves the old pack beside `out` as
    `.<name>.old-*`, which is said here rather than claimed away.)"""
    old = None
    if out.exists():
        old = out.with_name(f".{out.name}.old-{fresh.name.rsplit('.', 1)[-1]}")
        try:
            out.rename(old)
        except BaseException:
            shutil.rmtree(fresh, ignore_errors=True)
            raise
    try:
        fresh.rename(out)
    except BaseException:
        if old is not None:
            old.rename(out)
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    if old is not None:
        # The new pack is in place; a leftover old folder is only wasted space.
        shutil.rmtree(old, ignore_errors=True)


def _same_page(a: str, b: str) -> bool:
    """www.example.com/a/ and example.com/a are one page (a redirect can land on either)."""
    def key(url: str) -> tuple:
        parts = urllib.parse.urlsplit(url)
        return ((parts.hostname or "").removeprefix("www."), parts.path.rstrip("/") or "/", parts.query)
    return key(a) == key(b)


if __name__ == "__main__":
    raise SystemExit(main())
