"""Links to and from the owner's other sites (docs/family.js, nyc-deals ADR 0003).

A `#place=<place_id>` link from NYC Eats, the award roster or NYC Deals must
open exactly that restaurant here; and a row must show the other sites' badges
as escaped links, because this table is built as an HTML string. place_id is
published only for trusted Google matches (pipeline.write_dashboard_data).
"""
import json
from pathlib import Path

import pytest
from jsharness import DASHBOARDS, extract, run_node, source
from test_dashboard_filters import priced, run_apply_filters

FAMILY_JS = Path(__file__).resolve().parents[2] / "docs" / "family.js"


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_a_place_link_shows_that_restaurant_and_nothing_else(cuisine):
    rows = [dict(priced("Wanted", 90), place_id="ChIJwantedwanted"),
            dict(priced("Other", 80), place_id="ChIJotherother00"),
            dict(priced("Closed", 70), place_id="ChIJwantedwanted", closed=False)]
    rows[2]["name"] = "Also Wanted"
    got = run_apply_filters(cuisine, rows, {"f-closed": "yes"}, place="ChIJwantedwanted")
    assert sorted(got) == ["Also Wanted", "Wanted"]
    assert sorted(run_apply_filters(cuisine, rows, {"f-closed": "yes"})) == ["Also Wanted", "Other", "Wanted"]


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_badges_are_escaped_links_to_the_other_sites_only(cuisine):
    other = "italian" if cuisine == "omakase" else "omakase"
    links = {
        "sites": {
            cuisine: {"name": "this list", "url": "https://kejjeh.github.io/omakase/x/#place={place_id}"},
            other: {"name": "other list", "url": "https://kejjeh.github.io/omakase/y/#place={place_id}"},
            "roster": {"name": "NYC award roster", "url": "https://kejjeh.github.io/nyc-restaurants/#place={place_id}"},
        },
        "places": {"ChIJwantedwanted": {cuisine: "self", other: "#3 of 9", "roster": "<b>Star</b> & co"}},
    }
    src = source(cuisine)
    script = f"""
import {{ createRequire }} from 'node:module';
globalThis.Family = createRequire(import.meta.url)({json.dumps(str(FAMILY_JS))});
const FAMILY = {json.dumps(links)};
{extract(src, "function escAttr(")}
{extract(src, "function familyLinks(")}
console.log(JSON.stringify([familyLinks({{ place_id: 'ChIJwantedwanted' }}), familyLinks({{ place_id: null }})]));
"""
    html, none = run_node(script)
    assert none == ""
    assert "self" not in html
    assert "#3 of 9" in html and "&lt;b>Star&lt;/b> &amp; co" in html and "<b>" not in html
    assert 'href="https://kejjeh.github.io/nyc-restaurants/#place=ChIJwantedwanted"' in html


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_using_a_filter_leaves_the_linked_restaurant(cuisine):
    """Bug this prevents (found 2026-12-25): after a #place= link every filter was dead. The page kept
    showing the one linked restaurant whatever was chosen, until "Show all restaurants" was clicked."""
    src = source(cuisine)
    script = f"""
const ALL_DATA = [{{ name: 'Linked', place_id: 'ChIJwantedwanted', borough: 'Queens', n_sources: 1 }},
                  {{ name: 'Bronx Room', place_id: 'ChIJotherother00', borough: 'Bronx', n_sources: 1 }}];
let filtered = [], PLACE = null, RANK_MAP = null;
const location = {{ hash: '#place=ChIJwantedwanted', pathname: '/x/', search: '' }};
const history = {{ replaceState: (a, b, url) => {{ location.hash = url.includes('#') ? url : ''; }} }};
globalThis.Family = {{ placeFromHash: (h) => h.split('place=')[1] || null }};
const els = {{}};
const document = {{ getElementById: (id) => (els[id] ??= {{ value: '', hidden: true }}) }};
function updateStats() {{}}
function updateTable() {{}}
function updateChart() {{}}
{extract(src, "function priceBound(")}
{extract(src, "function applyFilters()")}
{extract(src, "function readPlace()")}
{extract(src, "function filterChanged()")}
readPlace(); applyFilters();
const linked = filtered.map((r) => r.name);
els['f-borough'].value = 'Bronx'; filterChanged();
console.log(JSON.stringify([linked, filtered.map((r) => r.name), location.hash, els['place-note'].hidden]));
"""
    assert run_node(script) == [["Linked"], ["Bronx Room"], "", True]
    # Every filter control goes through it.
    assert "addEventListener('change', applyFilters)" not in src
    assert "addEventListener('input', applyFilters)" not in src
