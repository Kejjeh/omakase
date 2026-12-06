"""Billed Places calls from this repo were invisible to the free-allowance cap.

omakase, nyc-restaurants and nyc-eats bill one Google account, but until 2026-12
only nyc-eats counted its calls. A ratings refresh here could spend allowance that
nyc-eats' cap believed it still had. Each request is now counted in the shared
ledger before it is sent, and the cap refuses the call without sending it.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

import scripts.step2_fetch_ratings as step2
from scripts.shared import google_ledger as G


def _counts():
    p = Path(os.environ["NYC_GOOGLE_LEDGER"])
    return json.loads(p.read_text(encoding="utf-8"))["months"][G.billing_month()]


class _Resp:
    def json(self):
        return {"status": "ZERO_RESULTS"}


def test_a_text_search_is_counted_before_it_is_sent(monkeypatch):
    seen = []

    def fake_get(url, params, timeout):
        seen.append(_counts()["legacy_text_search"])
        return _Resp()

    monkeypatch.setattr(step2.requests, "get", fake_get)
    step2.search_place("Sushi Nakazawa", "West Village", "k")
    assert seen == [1]
    assert _counts() == {"legacy_text_search": 1, "legacy_contact_data": 1,
                         "legacy_atmosphere_data": 1}


def test_a_pinned_lookup_counts_details_and_atmosphere_only(monkeypatch):
    monkeypatch.setattr(step2.requests, "get", lambda *a, **k: _Resp())
    step2.fetch_by_place_id("ChIJx", "k")
    assert _counts() == {"legacy_place_details": 1, "legacy_atmosphere_data": 1}


def test_at_the_cap_nothing_is_sent_and_nothing_is_counted(monkeypatch):
    p = Path(os.environ["NYC_GOOGLE_LEDGER"])
    p.write_text(json.dumps({"months": {G.billing_month(): {"legacy_atmosphere_data": G.CAP}}}),
                 encoding="utf-8")
    monkeypatch.setattr(step2.requests, "get",
                        lambda *a, **k: pytest.fail("a request was sent past the cap"))
    # step2 imports the module as `shared.google_ledger`, so use its class, not G's.
    with pytest.raises(step2.QuotaExhausted):
        step2.search_place("Masa", "Midtown", "k")
    assert _counts() == {"legacy_atmosphere_data": G.CAP}  # all or none: text search not counted


def test_the_billing_month_is_pacific():
    # 2026-12-01 05:00 UTC is still November 30 in Los Angeles.
    assert G.billing_month(datetime(2026, 12, 1, 5, tzinfo=timezone.utc)) == "2026-11"


def test_an_unknown_sku_is_refused_rather_than_left_uncapped():
    with pytest.raises(ValueError):
        G.reserve(["nearby_search_pro"])


def test_a_stale_lock_is_reported_not_broken(monkeypatch):
    monkeypatch.setattr(G, "LOCK_WAIT_S", 0.1)
    p = Path(os.environ["NYC_GOOGLE_LEDGER"])
    p.with_suffix(".lock").write_text("1", encoding="utf-8")
    with pytest.raises(RuntimeError, match="delete it"):
        G.reserve(G.skus_for_text_search())
    assert not p.exists()
