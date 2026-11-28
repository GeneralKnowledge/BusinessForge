"""businessforge-extract <url> --out <pack dir>

Writes <pack>/profile.json (a draft, nothing verified) and <pack>/review.txt (the
values a person must check). Packs of real businesses belong in the project's
files, never in this repository.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .draft import draft_profile, unverified_paths
from .fetch import DEFAULT_DELAY_SECONDS, FetchRefused, Site
from .parse import read_page

CATEGORIES = ["riding_school", "hair_and_beauty", "trades", "professional_services", "other"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="businessforge-extract", description=__doc__.split("\n\n")[0])
    ap.add_argument("url", help="the business's home page, https")
    ap.add_argument("--out", required=True, type=Path, help="pack directory to write")
    ap.add_argument("--category", choices=CATEGORIES, default="other")
    ap.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS, help="seconds between requests")
    args = ap.parse_args(argv)

    site = Site(root=args.url, delay=args.delay)
    try:
        page = site.get(args.url)
    except FetchRefused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"couldn't fetch {args.url}: {e}", file=sys.stderr)
        return 1

    facts = read_page(page.body.decode("utf-8", "replace"))
    profile = draft_profile(page.url, page.fetched, facts, args.category)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    review = unverified_paths(profile)
    (args.out / "review.txt").write_text("".join(f"{p}\n" for p in review), encoding="utf-8")
    print(f"wrote {args.out / 'profile.json'}; {len(review)} values to review")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
