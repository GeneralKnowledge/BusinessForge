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


_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _normalise(path: str) -> str:
    """One spelling for each path: non-ASCII and unsafe characters percent-encoded as
    UTF-8, escapes of unreserved characters decoded (%70 is p), other escapes kept
    and upper-cased (%2f stays %2F, so an encoded slash never becomes a separator)."""
    encoded = urllib.parse.quote(path, safe="/?=&;:@!$'()*+,-._~%")

    def fix(m: re.Match[str]) -> str:
        ch = chr(int(m.group(1), 16))
        return ch if ch in _UNRESERVED else m.group(0).upper()

    return re.sub(r"%([0-9A-Fa-f]{2})", fix, encoded)


def _matches(pattern: str, anchored: bool, path: str) -> bool:
    """Wildcard match with `*` (any run) and an optional end anchor, in O(len(pattern)
    x len(path)) at worst: no regular expressions, so no catastrophic backtracking."""
    if not anchored:
        pattern += "*"
    p = t = 0
    star = mark = -1
    while t < len(path):
        if p < len(pattern) and pattern[p] == "*":
            star, mark = p, t
            p += 1
        elif p < len(pattern) and pattern[p] == path[t]:
            p += 1
            t += 1
        elif star >= 0:
            p = star + 1
            mark += 1
            t = mark
        else:
            return False
    while p < len(pattern) and pattern[p] == "*":
        p += 1
    return p == len(pattern)


class Rules:
    def __init__(self, rules: list[tuple[bool, str]] | None = None):
        self._rules = []
        for allow, path in rules or []:
            if not path:
                continue
            anchored = path.endswith("$")
            norm = _normalise(path[:-1] if anchored else path)
            self._rules.append((allow, norm, anchored))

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
        # In a URL, * and $ are plain characters; in a rule they are operators, and a
        # rule names the plain character as %2A or %24 (RFC 9309 2.2.3).
        target = target.replace("*", "%2A").replace("$", "%24")
        if target == "/robots.txt":
            return True
        best: tuple[int, bool] | None = None
        for allow, norm, anchored in self._rules:
            if _matches(norm, anchored, target):
                key = (len(norm) + anchored, allow)
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]
