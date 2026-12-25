"""The landing page's restaurant counts were typed by hand, and went stale.

Bagels grew from 48 rows to 146 while its card still said "48 restaurants". run.py
writes them now. Each card is checked against the data file its dashboard loads.
"""
import json
import pathlib
import re

from scripts import pipeline

DOCS = pathlib.Path(__file__).resolve().parents[1] / "docs"


def test_each_card_shows_the_number_of_rows_on_its_dashboard():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    cards = re.findall(
        r'<a href="([a-z]+)/" class="cuisine-card">.*?<div class="cuisine-count">(\d+) restaurants</div>',
        html, re.S,
    )
    shown = {cuisine: int(count) for cuisine, count in cards}
    dashboards = {p.parent.name for p in DOCS.glob("*/index.html")}
    actual = {c: len(json.loads((DOCS / c / "data.json").read_text(encoding="utf-8"))) for c in dashboards}
    assert shown == actual


def test_a_run_updates_only_its_own_card(tmp_path):
    page = tmp_path / "index.html"
    before = (DOCS / "index.html").read_text(encoding="utf-8")
    page.write_text(before, encoding="utf-8")
    was = re.search(r'<a href="ramen/".*?(\d+) restaurants', before, re.S).group(1)
    assert pipeline.write_landing_count("ramen", 9999, page)
    after = page.read_text(encoding="utf-8")
    assert after != before and after.replace("9999 restaurants", f"{was} restaurants") == before


def test_a_list_without_a_card_changes_nothing(tmp_path):
    page = tmp_path / "index.html"
    page.write_text((DOCS / "index.html").read_text(encoding="utf-8"), encoding="utf-8")
    assert not pipeline.write_landing_count("philly", 5, page)
    assert page.read_text(encoding="utf-8") == (DOCS / "index.html").read_text(encoding="utf-8")
