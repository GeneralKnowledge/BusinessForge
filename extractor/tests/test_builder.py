"""The web pack builder, with a stand-in extractor (no network)."""

import json
import sys
import threading
import urllib.request
import zipfile
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer

import pytest

from businessforge_extract.builder import (
    BadRequest,
    Builder,
    accept_for_demo,
    check_address,
    job_id,
    make_handler,
)

FAKE = r'''
import json, sys
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("--out") + 1])
if "fails" in args[0]:
    print("couldn't fetch: refused", file=sys.stderr); sys.exit(1)
(out / "images" / "products").mkdir(parents=True)
(out / "images" / "products" / "1-1.jpg").write_bytes(b"\xff\xd8\xff")
f = lambda v: {"value": v, "source": "s1", "method": "html", "verified": False}
profile = {"schema": "business-profile/0", "id": "example", "category": "shop",
           "sources": {"s1": {"url": args[0], "fetched": "2026-11-28T20:00:00Z"}},
           "preview": {"status": "concept", "consent": "none"},
           "name": f("Example Shop"),
           "products": [{"name": f("Rug"), "price": f({"amount": "10.00", "currency": "GBP"})}]}
(out / "profile.json").write_text(json.dumps(profile))
(out / "review.txt").write_text("name\nproducts[0].name\nproducts[0].price\n")
'''


@pytest.fixture
def builder(tmp_path):
    script = tmp_path / "fake_extract.py"
    script.write_text(FAKE)
    return Builder(tmp_path / "packs", extractor=[sys.executable, str(script)])


def test_addresses_are_checked():
    assert check_address("example.co.uk") == "https://example.co.uk/"
    assert check_address(" https://Shop.Example.com/collections ") == "https://shop.example.com/collections"
    for bad in ["", "http://example.com", "https://localhost/", "https://10.0.0.1/", "https://a@example.com/",
                "https://example.com:8443/", "file:///etc/passwd", "https://exa mple.com/"]:
        with pytest.raises(BadRequest):
            check_address(bad)


def test_job_ids_name_the_site():
    now = datetime(2026, 11, 28, 20, 5, 1, tzinfo=timezone.utc)
    assert job_id("https://www.example.co.uk/", now) == "example.co.uk-20261128-200501"


def test_accepting_marks_every_value_and_lists_it():
    profile = {"sources": {"s1": {}}, "name": {"value": "A", "source": "s1", "verified": False},
               "services": [{"name": {"value": "B", "source": "s1", "verified": False},
                             "price": {"value": 1, "source": "s1", "verified": True}}]}
    assert accept_for_demo(profile) == ["name", "services[0].name"]
    assert profile["name"]["verified"] and profile["services"][0]["name"]["verified"]


def test_a_run_makes_an_importable_zip(builder):
    job = builder.submit("example.co.uk", "shop", accept=False)
    builder.run(builder.waiting.get())
    [done] = builder.jobs()
    assert done.id == job.id and done.state == "done", done.message
    assert (done.products, done.to_review, done.accepted) == (1, 3, None)
    with zipfile.ZipFile(builder.packs / job.id / f"{job.id}.zip") as z:
        names = set(z.namelist())
        assert {"profile.json", "review.txt", "images/products/1-1.jpg"} <= names
        assert "ACCEPTED.txt" not in names
        assert not json.loads(z.read("profile.json"))["name"]["verified"]


def test_accepted_runs_say_so(builder):
    job = builder.submit("example.co.uk", "shop", accept=True)
    builder.run(builder.waiting.get())
    [done] = builder.jobs()
    assert done.accepted == 3
    with zipfile.ZipFile(builder.packs / job.id / f"{job.id}.zip") as z:
        assert json.loads(z.read("profile.json"))["products"][0]["price"]["verified"]
        note = z.read("ACCEPTED.txt").decode()
        assert "without being checked one by one" in note and "products[0].price" in note


def test_failures_are_reported_and_offer_no_zip(builder):
    job = builder.submit("fails.example.com", "shop", accept=False)
    builder.run(builder.waiting.get())
    [done] = builder.jobs()
    assert done.state == "failed" and "refused" in done.message
    assert not (builder.packs / job.id / f"{job.id}.zip").exists()


def test_a_failing_validator_blocks_the_zip(builder):
    builder.validator = [sys.executable, "-c", "import sys; print('bad', file=sys.stderr); sys.exit(1)"]
    job = builder.submit("example.co.uk", "shop", accept=False)
    builder.run(builder.waiting.get())
    [done] = builder.jobs()
    assert done.state == "failed" and "profile checks" in done.message
    assert not (builder.packs / job.id / f"{job.id}.zip").exists()


def test_the_queue_is_capped(builder):
    for i in range(5):
        builder.submit(f"shop{i}.example.com", "shop", accept=False)
    with pytest.raises(BadRequest):
        builder.submit("one-more.example.com", "shop", accept=False)


def test_unfinished_runs_are_failed_after_a_restart(builder):
    builder.submit("example.co.uk", "shop", accept=False)
    again = Builder(builder.packs, extractor=builder.extractor)
    assert again.jobs()[0].state == "failed"


def test_page_form_and_downloads(builder):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(builder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        page = urllib.request.urlopen(base).read().decode()
        assert "Build pack" in page and "No runs yet" in page

        cross = urllib.request.Request(base + "build", data=b"address=example.co.uk&category=shop",
                                       headers={"Origin": "https://evil.example"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(cross)
        assert e.value.code == 403

        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "build", data=b"address=http%3A%2F%2Fexample.com&category=shop")
        assert e.value.code == 400 and "https" in e.value.read().decode()

        urllib.request.urlopen(base + "build", data=b"address=example.co.uk&category=shop&accept=1")
        builder.run(builder.waiting.get())
        job = builder.jobs()[0]
        page = urllib.request.urlopen(base).read().decode()
        assert f"{base}packs/{job.id}.zip" in page and "3 accepted for a demo" in page
        assert urllib.request.urlopen(f"{base}packs/{job.id}.zip").read()[:2] == b"PK"
        assert b"products[0].price" in urllib.request.urlopen(f"{base}packs/{job.id}/review.txt").read()
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "packs/..%2F..%2Fetc.zip")
    finally:
        server.shutdown()
