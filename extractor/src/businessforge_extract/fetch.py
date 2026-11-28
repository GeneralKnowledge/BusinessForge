"""Polite, guarded fetching.

Rules: https or http only, ports 80 and 443 only, no private, loopback, link-local
or metadata addresses (checked again on every redirect), robots.txt obeyed, a size
cap on every response, a page budget and a delay between requests to one site.
"""

from __future__ import annotations

import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timezone

USER_AGENT = "BusinessForge-extract/0.1 (preview research; obeys robots.txt)"
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 15
DEFAULT_DELAY_SECONDS = 3.0
DEFAULT_PAGE_BUDGET = 20


class FetchRefused(Exception):
    """The URL breaks a fetching rule; nothing was requested."""


@dataclass
class Page:
    url: str
    fetched: str  # RFC 3339 UTC
    content_type: str
    body: bytes


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_url(url: str, resolve=socket.getaddrinfo) -> None:
    """Refuses URLs that could reach anything but a public web server."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise FetchRefused(f"scheme {parts.scheme!r} is not http or https")
    if parts.username or parts.password:
        raise FetchRefused("URLs with credentials are refused")
    host = parts.hostname
    if not host:
        raise FetchRefused("no host")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in (80, 443):
        raise FetchRefused(f"port {port} is refused")
    try:
        infos = resolve(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise FetchRefused(f"can't resolve {host}: {e}") from e
    for info in infos:
        addr = ipaddress.ip_address(info[4][0])
        if not addr.is_global or addr.is_multicast:
            raise FetchRefused(f"{host} resolves to a non-public address")


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_GuardedRedirects())


def _get(url: str) -> Page:
    check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with _opener.open(req, timeout=TIMEOUT_SECONDS) as resp:
        body = resp.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise FetchRefused(f"{url} is larger than {MAX_BYTES} bytes")
        return Page(
            url=resp.geturl(),
            fetched=utc_now(),
            content_type=resp.headers.get("Content-Type", ""),
            body=body,
        )


@dataclass
class Site:
    """Fetches pages from one site within a budget, obeying its robots.txt."""

    root: str
    page_budget: int = DEFAULT_PAGE_BUDGET
    delay: float = DEFAULT_DELAY_SECONDS
    fetched: list[Page] = field(default_factory=list)
    _robots: urllib.robotparser.RobotFileParser | None = None
    _last: float = 0.0

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if self._last and gap < self.delay:
            time.sleep(self.delay - gap)
        self._last = time.monotonic()

    def _allowed(self, url: str) -> bool:
        if self._robots is None:
            parts = urllib.parse.urlsplit(self.root)
            robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
            self._robots = urllib.robotparser.RobotFileParser()
            try:
                self._wait()
                page = _get(robots_url)
                self._robots.parse(page.body.decode("utf-8", "replace").splitlines())
            except (urllib.error.HTTPError, urllib.error.URLError, FetchRefused):
                # No readable robots.txt: allowed, as crawlers conventionally treat it.
                self._robots.parse([])
        return self._robots.can_fetch(USER_AGENT, url)

    def get(self, url: str) -> Page:
        if urllib.parse.urlsplit(url).netloc != urllib.parse.urlsplit(self.root).netloc:
            raise FetchRefused("only pages on the business's own site are fetched")
        if len(self.fetched) >= self.page_budget:
            raise FetchRefused(f"page budget of {self.page_budget} used")
        if not self._allowed(url):
            raise FetchRefused(f"robots.txt disallows {url}")
        self._wait()
        page = _get(url)
        self.fetched.append(page)
        return page
