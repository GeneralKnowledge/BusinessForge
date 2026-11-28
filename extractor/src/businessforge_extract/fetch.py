"""Polite, guarded fetching.

Rules: https or http only, ports 80 and 443 only, no private, loopback, link-local
or metadata addresses. The host is resolved once, the addresses are checked, and the
connection goes to a checked address (the hostname is kept for the Host header, SNI
and certificate checks), so a second DNS answer can't redirect the request.

Redirects are followed by hand, one hop at a time, and each hop goes through the
same policy as a first request: address check, same site (or its www twin),
robots.txt for that host, the page budget and the delay. Every body is read with
a size cap, redirect bodies included.

robots.txt (RFC 9309, read by robots.py): a 4xx answer means no rules (crawl
allowed); a 5xx answer or a network failure stops the fetch and is not cached, so a
later attempt retries. Its redirects are followed through the same checks, and
one that leaves the site stops the fetch.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .robots import Rules

USER_AGENT = "BusinessForge-extract/0.1 (preview research; obeys robots.txt)"
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 15
DEFAULT_DELAY_SECONDS = 3.0
DEFAULT_PAGE_BUDGET = 20
MAX_REDIRECTS = 5


class FetchRefused(Exception):
    """The URL breaks a fetching rule, or robots.txt couldn't be read; nothing more was requested."""


@dataclass
class Page:
    url: str
    fetched: str  # RFC 3339 UTC
    content_type: str
    body: bytes


@dataclass
class Response:
    status: int
    headers: http.client.HTTPMessage
    body: bytes


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_url(url: str, resolve=None) -> str:
    """Refuses URLs that could reach anything but a public web server.

    Returns the checked address to connect to.
    """
    resolve = resolve or socket.getaddrinfo
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise FetchRefused(f"scheme {parts.scheme!r} is not http or https")
    if parts.username or parts.password:
        raise FetchRefused("URLs with credentials are refused")
    host = parts.hostname
    if not host:
        raise FetchRefused("no host")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as e:
        raise FetchRefused(f"bad port: {e}") from e
    if port not in (80, 443):
        raise FetchRefused(f"port {port} is refused")
    try:
        infos = resolve(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise FetchRefused(f"can't resolve {host}: {e}") from e
    if not infos:
        raise FetchRefused(f"can't resolve {host}")
    for info in infos:
        addr = ipaddress.ip_address(info[4][0])
        if not addr.is_global or addr.is_multicast:
            raise FetchRefused(f"{host} resolves to a non-public address")
    return infos[0][4][0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, address: str, **kw):
        super().__init__(host, **kw)
        self._address = address

    def connect(self):
        self.sock = socket.create_connection((self._address, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str, **kw):
        super().__init__(host, context=ssl.create_default_context(), **kw)
        self._address = address

    def connect(self):
        sock = socket.create_connection((self._address, self.port), self.timeout)
        # SNI and certificate verification use the hostname, not the address.
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _request(url: str) -> Response:
    """One GET, no redirects followed, body capped at MAX_BYTES."""
    address = check_url(url)
    parts = urllib.parse.urlsplit(url)
    cls = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
    port = parts.port or (443 if parts.scheme == "https" else 80)
    conn = cls(parts.hostname, address, port=port, timeout=TIMEOUT_SECONDS)
    path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
    try:
        conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
        resp = conn.getresponse()
        body = resp.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise FetchRefused(f"{url} is larger than {MAX_BYTES} bytes")
        return Response(resp.status, resp.headers, body)
    finally:
        conn.close()


def _same_site(a: str, b: str) -> bool:
    """True for the same host, or a host and its www twin."""

    def bare(h: str) -> str:
        return h.removeprefix("www.")

    return bare(a.lower()) == bare(b.lower())


@dataclass
class Site:
    """Fetches pages from one site within a budget, obeying its robots.txt."""

    root: str
    page_budget: int = DEFAULT_PAGE_BUDGET
    delay: float = DEFAULT_DELAY_SECONDS
    fetched: list[Page] = field(default_factory=list)
    _robots: dict[str, Rules] = field(default_factory=dict)
    _requests: int = 0
    _last: float = 0.0
    _request = staticmethod(_request)

    def _host(self) -> str:
        return urllib.parse.urlsplit(self.root).hostname or ""

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if self._last and gap < self.delay:
            time.sleep(self.delay - gap)
        self._last = time.monotonic()

    def _send(self, url: str) -> Response:
        if self._requests >= self.page_budget:
            raise FetchRefused(f"request budget of {self.page_budget} used")
        self._requests += 1
        self._wait()
        return self._request(url)

    def _allowed(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        key = f"{parts.scheme}://{parts.netloc}"
        robots = self._robots.get(key)
        if robots is None:
            robots = self._load_robots(key)
            self._robots[key] = robots
        return robots.allows(url)

    def _load_robots(self, key: str) -> Rules:
        """robots.txt for one authority. Redirects are followed (up to 5) through the
        same checks, and the rules found apply to the original authority."""
        url = f"{key}/robots.txt"
        for _ in range(MAX_REDIRECTS + 1):
            if not _same_site(urllib.parse.urlsplit(url).hostname or "", self._host()):
                raise FetchRefused(f"robots.txt for {key} redirects off the site; not fetching")
            try:
                resp = self._send(url)
            except (OSError, http.client.HTTPException) as e:
                raise FetchRefused(f"couldn't read robots.txt for {key}: {e}") from e
            if resp.status in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                if not location:
                    raise FetchRefused(f"robots.txt for {key} redirected without a Location")
                url = urllib.parse.urljoin(url, location)
                continue
            if 200 <= resp.status < 300:
                return Rules.parse(resp.body.decode("utf-8", "replace"))
            if 400 <= resp.status < 500:
                return Rules()  # unavailable: no rules
            raise FetchRefused(f"robots.txt for {key} answered {resp.status}; try later")
        raise FetchRefused(f"robots.txt for {key}: more than {MAX_REDIRECTS} redirects")

    def get(self, url: str) -> Page:
        for _ in range(MAX_REDIRECTS + 1):
            host = urllib.parse.urlsplit(url).hostname or ""
            if not _same_site(host, self._host()):
                raise FetchRefused("only pages on the business's own site are fetched")
            if not self._allowed(url):
                raise FetchRefused(f"robots.txt disallows {url}")
            try:
                resp = self._send(url)
            except (OSError, http.client.HTTPException) as e:
                raise FetchRefused(f"couldn't fetch {url}: {e}") from e
            if resp.status in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                if not location:
                    raise FetchRefused(f"{url} redirected without a Location")
                url = urllib.parse.urljoin(url, location)
                continue
            if not 200 <= resp.status < 300:
                raise FetchRefused(f"{url} answered {resp.status}")
            page = Page(url, utc_now(), resp.headers.get("Content-Type", ""), resp.body)
            self.fetched.append(page)
            return page
        raise FetchRefused(f"more than {MAX_REDIRECTS} redirects")
