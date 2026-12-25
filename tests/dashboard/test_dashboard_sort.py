"""Sorting the table by a column that is not a plain number.

Two defects found by clicking every header in a real browser:

* Michelin sorted by spelling: descending put "recommended" and "none" above
  "bib-gourmand" and "1-star". Where most rows have no award (pizza, ramen,
  dim sum) the click threw, because the missing award was replaced by
  -Infinity and then compared with text, and the table kept its old order.
* Specialty (omakase) sorted by `r.specialty`, a field no row has, so the
  header showed a sort arrow over an unsorted table.

These run the shipped JavaScript under node. See jsharness.py for why.
"""

import json
import re

import pytest
from jsharness import DASHBOARDS, DOCS, extract, run_node, source

MICHELIN_DASHBOARDS = [c for c in DASHBOARDS if c != "omakase"]


def run_sort(cuisine: str, rows: list[dict], col: str, *, asc: bool) -> list[str]:
    """Return row names in the order the shipped comparator puts them."""
    src = source(cuisine)
    mich = re.search(r"^const MICH_ORDER = .*$", src, re.M)
    script = f"""
const rows = {json.dumps(rows)};
let sortCol = {json.dumps(col)};
let sortAsc = {json.dumps(asc)};
{mich.group(0) if mich else ""}
{extract(src, "function sortValue(")}
{extract(src, "function compareRows(")}
console.log(JSON.stringify([...rows].sort(compareRows).map(r => r.name)));
"""
    return run_node(script)


AWARDS = [
    {"name": "Unknown A", "michelin": None},
    {"name": "Rec", "michelin": "recommended"},
    {"name": "Star", "michelin": "1-star"},
    {"name": "None", "michelin": "none"},
    {"name": "Unknown B", "michelin": None},
    {"name": "Bib", "michelin": "bib-gourmand"},
    {"name": "Two stars", "michelin": "2-star"},
]


@pytest.mark.parametrize("cuisine", MICHELIN_DASHBOARDS)
def test_michelin_sorts_by_award_not_spelling(cuisine):
    assert run_sort(cuisine, AWARDS, "michelin", asc=False) == [
        "Two stars", "Star", "Bib", "Rec", "None", "Unknown A", "Unknown B",
    ]


@pytest.mark.parametrize("cuisine", MICHELIN_DASHBOARDS)
def test_an_unknown_award_stays_last_when_ascending(cuisine):
    assert run_sort(cuisine, AWARDS, "michelin", asc=True) == [
        "None", "Rec", "Bib", "Star", "Two stars", "Unknown A", "Unknown B",
    ]


def test_specialty_sorts_by_the_badge_shown():
    rows = [
        {"name": "Plain"},
        {"name": "Wagyu", "wagyu_offered": True},
        {"name": "Both", "ayce_wagyu_offered": True, "wagyu_offered": True},
        {"name": "AYCE", "ayce_offered": True},
    ]
    assert run_sort("omakase", rows, "specialty", asc=False) == ["Both", "AYCE", "Wagyu", "Plain"]
    assert run_sort("omakase", rows, "specialty", asc=True) == ["Wagyu", "AYCE", "Both", "Plain"]


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_text_and_number_columns_still_sort(cuisine):
    rows = [
        {"name": "B", "composite_rating": 4.1},
        {"name": "Unrated", "composite_rating": None},
        {"name": "A", "composite_rating": 4.5},
        {"name": "C", "composite_rating": 0},
    ]
    assert run_sort(cuisine, rows, "composite_rating", asc=False) == ["A", "B", "C", "Unrated"]
    assert run_sort(cuisine, rows, "composite_rating", asc=True) == ["C", "B", "A", "Unrated"]
    assert run_sort(cuisine, rows, "name", asc=True) == ["A", "B", "C", "Unrated"]


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_every_sortable_column_is_a_real_field(cuisine):
    """A header whose column no row carries sorts nothing while claiming to."""
    src = source(cuisine)
    rows = json.loads((DOCS / cuisine / "data.json").read_text(encoding="utf-8"))
    derived = {"_hood", "specialty"}  # built in the page: hoodLabel() and sortValue()
    columns = set(re.findall(r'<th data-col="([^"]+)"', src))
    assert columns - derived <= set(rows[0])
