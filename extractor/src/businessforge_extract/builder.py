"""businessforge-builder --packs <dir>: a small web page that turns a business's
address into a pack the iPhone preview imports.

For Reuben's own tests, on his laptop, reached over his tailnet (`tailscale serve`
in front of it). It listens on 127.0.0.1 only. It is not a public service: there
are no accounts, and anyone who can reach the page can start a run.

Each run is the extractor's command line in a child process, one run at a time,
with no language model (no API key anywhere near it). The pack is checked with
`validate-profile` when `--validator` names it, then zipped with its files at the
zip's root, the layout Device Lab imports. Packs of real businesses stay in
`--packs`, outside the repository.

"Accept for a demo" is the person running the page deciding to mark every value
verified without checking each one. The pack stays a concept, and ACCEPTED.txt in
the zip says so and lists every value it marked.
"""

from __future__ import annotations

import argparse
import html
import json
import queue
import re
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .cli import CATEGORIES
from .draft import unverified_paths

MAX_WAITING = 5
RUN_TIMEOUT_SECONDS = 15 * 60
_JOB_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{0,80}-\d{8}-\d{6}$")


class BadRequest(ValueError):
    pass


def check_address(raw: str) -> str:
    """An https address with a public-looking host name, without credentials, port,
    query or fragment. The fetcher applies its own stricter rules (public addresses
    only, robots.txt) when it runs."""
    text = (raw or "").strip()
    if not text:
        raise BadRequest("Enter the business's web address.")
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urllib.parse.urlsplit(text)
        port = parts.port
    except ValueError:
        raise BadRequest("That isn't a web address.") from None
    host = (parts.hostname or "").lower()
    if parts.scheme != "https":
        raise BadRequest("Use an https address.")
    if parts.username or parts.password or port not in (None, 443):
        raise BadRequest("Leave out user names and port numbers.")
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise BadRequest("Use the business's own domain name, such as example.co.uk.")
    return f"https://{host}{parts.path or '/'}"


def job_id(address: str, now: datetime) -> str:
    host = urllib.parse.urlsplit(address).hostname or "site"
    return f"{host.removeprefix('www.')[:80]}-{now:%Y%m%d-%H%M%S}"


def accept_for_demo(profile: dict) -> list[str]:
    """Marks every unverified value verified and returns their paths."""
    paths = unverified_paths(profile)

    def walk(node) -> None:
        if isinstance(node, dict):
            if "verified" in node and "source" in node:
                node["verified"] = True
                return
            for k, v in node.items():
                if k not in ("sources", "preview"):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(profile)
    return paths


def zip_pack(pack: Path, target: Path) -> None:
    """The pack's files at the zip's root, written beside the target and then moved into place."""
    partial = target.with_name(target.name + ".partial")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(pack.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(pack).as_posix())
    partial.replace(target)


@dataclass
class Job:
    id: str
    address: str
    category: str
    accept: bool
    state: str = "waiting"  # waiting, running, done, failed
    queued: str = ""
    finished: str = ""
    message: str = ""
    to_review: int | None = None
    accepted: int | None = None
    products: int | None = None
    services: int | None = None
    log: list[str] = field(default_factory=list)


class Builder:
    """Runs jobs one at a time and keeps each job's record in `<packs>/<id>/job.json`."""

    def __init__(self, packs: Path, validator: list[str] | None = None, delay: float | None = None,
                 extractor: list[str] | None = None):
        self.packs = packs
        self.validator = validator
        self.delay = delay
        self.extractor = extractor or [sys.executable, "-m", "businessforge_extract.cli"]
        self.waiting: queue.Queue[Job] = queue.Queue()
        self.lock = threading.Lock()
        packs.mkdir(parents=True, exist_ok=True)
        for record in packs.glob("*/job.json"):  # a run cut short by a restart doesn't stay "running"
            job = self._read(record)
            if job and job.state in ("waiting", "running"):
                job.state, job.message = "failed", "The builder stopped before this run finished."
                self.save(job)

    def _read(self, record: Path) -> Job | None:
        try:
            return Job(**json.loads(record.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return None

    def save(self, job: Job) -> None:
        folder = self.packs / job.id
        folder.mkdir(exist_ok=True)
        tmp = folder / "job.json.partial"
        tmp.write_text(json.dumps(asdict(job), indent=2) + "\n", encoding="utf-8")
        tmp.replace(folder / "job.json")

    def jobs(self) -> list[Job]:
        found = [self._read(p) for p in self.packs.glob("*/job.json")]
        return sorted((j for j in found if j), key=lambda j: j.queued, reverse=True)

    def submit(self, address: str, category: str, accept: bool) -> Job:
        address = check_address(address)
        if category not in CATEGORIES:
            raise BadRequest("Choose a category.")
        with self.lock:
            if self.waiting.qsize() >= MAX_WAITING:
                raise BadRequest("Too many runs are waiting. Try again when one finishes.")
            now = datetime.now(timezone.utc)
            job = Job(id=job_id(address, now), address=address, category=category, accept=accept,
                      queued=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
            if (self.packs / job.id).exists():
                raise BadRequest("A run for that address started a moment ago.")
            self.save(job)
            self.waiting.put(job)
        return job

    def serve_forever(self) -> None:
        while True:
            self.run(self.waiting.get())

    def run(self, job: Job) -> None:
        folder = self.packs / job.id
        pack = folder / "pack"
        job.state = "running"
        self.save(job)
        try:
            cmd = [*self.extractor, job.address, "--out", str(pack), "--category", job.category]
            if self.delay is not None:
                cmd += ["--delay", str(self.delay)]
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
            job.log = (done.stdout + done.stderr).strip().splitlines()[-20:]
            if done.returncode != 0:
                raise RuntimeError(job.log[-1] if job.log else f"the extractor stopped ({done.returncode})")

            profile_path = pack / "profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            job.products = len(profile.get("products", []))
            job.services = len(profile.get("services", []))
            job.to_review = len(unverified_paths(profile))
            if job.accept:
                paths = accept_for_demo(profile)
                job.accepted = len(paths)
                profile_path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                (pack / "ACCEPTED.txt").write_text(
                    f"Accepted for a demo in the BusinessForge builder on {day}.\n"
                    "Every value below was marked verified without being checked one by one.\n"
                    "The pack is a concept preview, not an official app.\n\n" + "".join(f"{p}\n" for p in paths),
                    encoding="utf-8")

            if self.validator:
                check = subprocess.run([*self.validator, str(profile_path)], capture_output=True, text=True,
                                       timeout=60)
                if check.returncode != 0:
                    job.log += check.stderr.strip().splitlines()[-20:]
                    raise RuntimeError("The pack didn't pass the profile checks.")

            zip_pack(pack, folder / f"{job.id}.zip")
            job.state = "done"
            job.message = "Ready to import."
        except subprocess.TimeoutExpired:
            job.state, job.message = "failed", "The run took longer than 15 minutes."
        except Exception as e:  # a failed run is reported on the page, the builder carries on
            job.state, job.message = "failed", str(e)[:300]
        job.finished = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.save(job)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BusinessForge builder</title>
<style>
:root {{ color-scheme: light dark; --line: #8884; }}
body {{ font: 16px/1.45 -apple-system, system-ui, sans-serif; max-width: 46rem; margin: 0 auto; padding: 1rem; }}
form {{ display: grid; gap: .6rem; padding: 1rem; border: 1px solid var(--line); border-radius: 12px; }}
input[type=text], select {{ font: inherit; padding: .5rem; border-radius: 8px; border: 1px solid var(--line); }}
button {{ font: inherit; padding: .6rem; border-radius: 8px; border: 0; background: #0a64d8; color: white; }}
.job {{ border-bottom: 1px solid var(--line); padding: .8rem 0; overflow-wrap: anywhere; }}
.state {{ font-weight: 600; }} .failed {{ color: #c62828; }} .done {{ color: #2e7d32; }}
small {{ opacity: .75; }} .error {{ color: #c62828; }}
</style>{refresh}</head><body>
<h1>BusinessForge builder</h1>
<p><small>Makes a concept pack for the Business Preview in Device Lab. Tests only, never published.</small></p>
{error}
<form method="post" action="build">
<label>Web address<br><input type="text" name="address" placeholder="example.co.uk" required></label>
<label>Category<br><select name="category">{categories}</select></label>
<label><input type="checkbox" name="accept" value="1"> Accept every value for a demo (I'm choosing not to check them one by one)</label>
<button type="submit">Build pack</button>
</form>
<h2>Runs</h2>
{jobs}
</body></html>
"""


def render(builder: Builder, base: str, error: str = "") -> str:
    jobs = builder.jobs()
    rows = []
    for j in jobs:
        bits = [f'<span class="state {j.state}">{html.escape(j.state)}</span> '
                f'{html.escape(j.address)} <small>{html.escape(j.category)} · {html.escape(j.queued)}</small>']
        counts = [f"{n} {label}" for n, label in ((j.products, "products"), (j.services, "services"))
                  if n]
        if j.to_review is not None:
            counts.append(f"{j.accepted} accepted for a demo" if j.accept else f"{j.to_review} values to review")
        if counts:
            bits.append(f"<br><small>{html.escape(', '.join(counts))}</small>")
        if j.message:
            bits.append(f"<br>{html.escape(j.message)}")
        if j.state == "done":
            link = f"{base}packs/{j.id}.zip"
            bits.append(f'<br>Import address: <a href="{html.escape(link)}">{html.escape(link)}</a>')
        if j.state in ("done", "failed"):
            bits.append(f' · <a href="packs/{html.escape(j.id)}/review.txt">review list</a>')
        rows.append(f'<div class="job">{"".join(bits)}</div>')
    busy = any(j.state in ("waiting", "running") for j in jobs)
    return PAGE.format(
        refresh='<meta http-equiv="refresh" content="10">' if busy else "",
        error=f'<p class="error">{html.escape(error)}</p>' if error else "",
        categories="".join(f'<option value="{c}"{" selected" if c == "shop" else ""}>{c.replace("_", " ")}</option>'
                           for c in CATEGORIES),
        jobs="".join(rows) or "<p>No runs yet.</p>",
    )


def make_handler(builder: Builder, public_url: str | None = None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "businessforge-builder"

        def _base(self) -> str:
            if public_url:
                return public_url.rstrip("/") + "/"
            host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "localhost"
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            return f"{proto}://{host}/"

        def _send(self, status: int, body: bytes, kind: str, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            if path == "/":
                return self._send(200, render(builder, self._base()).encode(), "text/html; charset=utf-8")
            m = re.fullmatch(r"/packs/([^/]+)\.zip", path)
            if m and _JOB_ID.match(m.group(1)):
                return self._file(builder.packs / m.group(1) / f"{m.group(1)}.zip", "application/zip",
                                  {"Content-Disposition": f'attachment; filename="{m.group(1)}.zip"'})
            m = re.fullmatch(r"/packs/([^/]+)/review\.txt", path)
            if m and _JOB_ID.match(m.group(1)):
                return self._file(builder.packs / m.group(1) / "pack" / "review.txt", "text/plain; charset=utf-8")
            self._send(404, b"Not found\n", "text/plain")

        def _file(self, path: Path, kind: str, extra: dict | None = None) -> None:
            try:
                body = path.read_bytes()
            except OSError:
                return self._send(404, b"Not found\n", "text/plain")
            self._send(200, body, kind, extra)

        def do_POST(self) -> None:
            if urllib.parse.urlsplit(self.path).path != "/build":
                return self._send(404, b"Not found\n", "text/plain")
            origin = self.headers.get("Origin")
            if origin and urllib.parse.urlsplit(origin).netloc != urllib.parse.urlsplit(self._base()).netloc:
                return self._send(403, b"Forbidden\n", "text/plain")  # another site's form can't start runs
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4096:
                return self._send(413, b"Too large\n", "text/plain")
            form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
            try:
                builder.submit(form.get("address", [""])[0], form.get("category", [""])[0],
                               form.get("accept", [""])[0] == "1")
            except BadRequest as e:
                return self._send(400, render(builder, self._base(), str(e)).encode(), "text/html; charset=utf-8")
            self._send(303, b"", "text/plain", {"Location": "./"})

        def log_message(self, fmt, *args) -> None:  # addresses typed in stay out of the log
            sys.stderr.write(f"{self.log_date_time_string()} {self.command} {urllib.parse.urlsplit(self.path).path}\n")

    return Handler


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="businessforge-builder", description=__doc__.split("\n\n")[0])
    ap.add_argument("--packs", required=True, type=Path, help="folder for runs and their packs (outside the repository)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--validator", default=None,
                    help="path to the validate-profile binary; packs that fail it aren't offered")
    ap.add_argument("--public-url", default=None,
                    help="the address the phone uses, such as https://<laptop>.<tailnet>.ts.net:9444/ (for the import links)")
    ap.add_argument("--delay", type=float, default=None, help="seconds between requests (the extractor's default otherwise)")
    args = ap.parse_args(argv)

    builder = Builder(args.packs.resolve(), [args.validator] if args.validator else None, args.delay)
    threading.Thread(target=builder.serve_forever, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(builder, args.public_url))
    print(f"builder on http://127.0.0.1:{args.port}/, packs in {args.packs}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
