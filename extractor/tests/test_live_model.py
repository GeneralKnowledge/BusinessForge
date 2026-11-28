"""One real call to the model, to prove the request, structured output and streaming work
together. Off by default so ordinary runs and CI stay offline and free:

    BF_LIVE_MODEL=1 ANTHROPIC_API_KEY=... pytest -q tests/test_live_model.py

The page is made up. It costs a few pence. Run it by hand before calling a new model,
prompt or schema stable (README, "Release check"): normal CI never calls the model.
"""

import os

import pytest

from businessforge_extract import llm

pytestmark = pytest.mark.skipif(
    os.environ.get("BF_LIVE_MODEL") != "1" or not os.environ.get("ANTHROPIC_API_KEY"),
    reason="live model test: set BF_LIVE_MODEL=1 and ANTHROPIC_API_KEY",
)

PAGE = """Example Yard Riding School
Prices
Private lesson (30 minutes) £45
Group lesson £35 per rider
Opening hours
Monday to Friday 09:00 - 17:00
Saturday 9am - 1pm
Sunday closed
Call 01632 960000 or email hello@example.com"""


def test_live_model_reads_a_made_up_page():
    pages = {"s1": ("https://example.com/prices", PAGE)}
    answer = llm.ask(pages, "riding_school")
    assert set(answer) == {"services", "hours", "contact"}
    reading = llm.check(answer, pages)
    prices = {s["name"]: s.get("price", {}).get("amount") for s in reading.services}
    assert "45.00" in prices.values() and "35.00" in prices.values(), (prices, reading.dropped)
    days = {h["day"]: (h["opens"], h["closes"]) for h in reading.hours}
    assert days.get("monday") == ("09:00", "17:00"), (days, reading.dropped)
    assert days.get("saturday") == ("09:00", "13:00"), (days, reading.dropped)
    assert "sunday" not in days
    # Every value kept carries its evidence: it cites the one page, and its quote is on it.
    cited = {item["source"] for group in (reading.services, reading.hours, reading.contact) for item in group}
    assert cited == {"s1"}, cited
    for raw in answer["services"] + answer["hours"] + answer["contact"]:
        if raw.get("source") == "s1" and raw.get("quote"):
            assert llm._squash(raw["quote"]) in llm._squash(PAGE), raw
