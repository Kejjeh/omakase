"""The masthead says when the Google ratings were read, from the rows themselves.

It used to show the month of data.json's Last-Modified header, which GitHub Pages sets to the
last deploy: ratings fetched in July read "December 2026" after any unrelated change.
"""
import json

import pytest
from jsharness import DASHBOARDS, extract, run_node, source


def row(day, trusted=True):
    return {"google_checked": day, "google_trusted": trusted}


@pytest.mark.parametrize("cuisine", DASHBOARDS)
@pytest.mark.parametrize("rows, want", [
    ([row("2026-11-10"), row("2026-07-18"), row(None)], "July to November 2026"),
    ([row("2026-11-30"), row("2026-11-01")], "November 2026"),
    ([row("2026-12-31"), row("2027-01-01")], "December 2026 to January 2027"),
    ([row("2026-11-10"), row("2026-01-01", trusted=False)], "November 2026"),  # not the rating we rank on
    ([row(None)], ""),
])
def test_the_masthead_dates_come_from_the_ratings(cuisine, rows, want):
    src = source(cuisine)
    script = f"{extract(src, 'function ratingMonths(')}\nconsole.log(JSON.stringify(ratingMonths({json.dumps(rows)})));"
    assert run_node(script) == want


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_every_trusted_row_carries_its_date(cuisine):
    from scripts.shared import paths
    data = json.loads((paths.data_dir(cuisine).parents[2] / "docs" / cuisine / "data.json").read_text(encoding="utf-8"))
    assert [r["name"] for r in data if r["google_trusted"] and r["raw_rating"] and not r["google_checked"]] == []
