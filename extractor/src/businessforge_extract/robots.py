"""robots.txt rules, as RFC 9309 reads them.

Python's urllib.robotparser ignores `*` and `$` in paths, so `Disallow: /*` would
let everything through. This matcher follows the RFC: the group for our product
token (or `*` when none names us), `*` matches any run of characters, `$` anchors
the end, the longest matching rule wins, and allow wins a tie.
"""

from __future__ import annotations

import re
import urllib.parse

PRODUCT_TOKEN = "businessforge-extract"


def _pattern(path: str) -> re.Pattern[str]:
    anchored = path.endswith("$")
    if anchored:
        path = path[:-1]
    body = ".*".join(re.escape(_normalise(part)) for part in path.split("*"))
    return re.compile(body + ("$" if anchored else ""))


def _normalise(path: str) -> str:
    """Percent-encodes what needs it and upper-cases escapes, so both sides compare alike."""
    return re.sub(r"%[0-9a-f]{2}", lambda m: m.group(0).upper(),
                  urllib.parse.quote(path, safe="/?=&;:@!$'()*+,-._~%"))


class Rules:
    def __init__(self, rules: list[tuple[bool, str]] | None = None):
        self._rules = [(allow, path, _pattern(path)) for allow, path in (rules or []) if path]

    @classmethod
    def parse(cls, text: str) -> Rules:
        groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
        agents: list[str] = []
        rules: list[tuple[bool, str]] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (s.strip() for s in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    groups.append((agents, rules))
                    agents, rules, in_rules = [], [], False
                agents.append(value.lower())
            elif key in ("allow", "disallow") and agents:
                in_rules = True
                rules.append((key == "allow", value))
        if agents:
            groups.append((agents, rules))

        mine = [r for a, r in groups if PRODUCT_TOKEN in a]
        chosen = mine or [r for a, r in groups if "*" in a]
        return cls([rule for group in chosen for rule in group])

    def allows(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        target = _normalise(parts.path or "/") + (f"?{_normalise(parts.query)}" if parts.query else "")
        if target == "/robots.txt":
            return True
        best: tuple[int, bool] | None = None
        for allow, path, pattern in self._rules:
            if pattern.match(target):
                key = (len(path), allow)
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]
