"""businessforge-extract <url> --out <pack dir> [--llm]

Reads the home page and up to --pages of the site's own pages about services,
prices, hours and booking, and writes <pack>/profile.json (a draft, nothing
verified), <pack>/review.txt (every value a person must check, plus conflicts and
anything dropped) and <pack>/pages/ (the text that was read, for the reviewer).
With --llm, a language model reads services, prices and hours from page text;
each value it gives must quote the page it cites, or it is dropped.
Packs of real businesses belong in the project's files, never in this repository.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .discover import booking_links, pick_pages
from .draft import add_booking, add_page_facts, add_reading, add_source, draft_profile, unverified_paths
from .fetch import DEFAULT_DELAY_SECONDS, DEFAULT_PAGE_BUDGET, FetchRefused, Site
from .parse import decode, read_page

CATEGORIES = ["riding_school", "hair_and_beauty", "trades", "professional_services", "other"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="businessforge-extract", description=__doc__.split("\n\n")[0])
    ap.add_argument("url", help="the business's home page, https")
    ap.add_argument("--out", required=True, type=Path, help="pack directory to write")
    ap.add_argument("--category", choices=CATEGORIES, default="other")
    ap.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS, help="seconds between requests")
    ap.add_argument("--pages", type=int, default=8, help="most same-site pages to read after the home page")
    ap.add_argument("--llm", action="store_true", help="read services, prices and hours with a language model")
    ap.add_argument("--model", default=None, help="model for --llm (default: the extractor's choice)")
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
        if any(page.url == u for _, u, _ in read):
            continue
        sid = add_source(profile, page.url, page.fetched)
        facts = read_page(decode(page.body, page.content_type))
        add_page_facts(profile, sid, facts)
        texts[sid] = (page.url, facts.text)
        read.append((sid, page.url, facts))

    for sid, url, facts in read:
        for link, provider in booking_links(url, facts):
            add_booking(profile, sid, link)
            notes.append(f"booking provider: {provider} ({link}, linked from {sid})")

    if args.llm:
        from . import llm

        try:
            answer = llm.ask(texts, args.category, model=args.model or llm.DEFAULT_MODEL)
        except Exception as e:  # the draft without the model is still useful
            notes.append(f"language model step failed: {type(e).__name__}: {e}")
        else:
            reading = llm.check(answer, texts)
            add_reading(profile, reading)
            notes += [f"conflict: {c}" for c in llm.conflicts(reading.services)]
            notes += [f"dropped: {d}" for d in reading.dropped]
            _, cut = llm.prompt(texts, args.category)
            notes += [f"cut to {llm.MAX_PAGE_CHARS} characters for the model: {sid}" for sid in cut]

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "pages").mkdir(exist_ok=True)
    for sid, (url, text) in texts.items():
        (args.out / "pages" / f"{sid}.txt").write_text(f"{url}\n\n{text}\n", encoding="utf-8")
    (args.out / "profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    review = unverified_paths(profile)
    body = "".join(f"{p}\n" for p in review)
    if notes:
        body += "\n# notes\n" + "".join(f"{n}\n" for n in notes)
    (args.out / "review.txt").write_text(body, encoding="utf-8")
    print(f"wrote {args.out / 'profile.json'}; {len(texts)} pages read, {len(review)} values to review")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
