"""docs/map.js: the map under every cuisine's rankings, and its wiring into each dashboard.

Bugs these prevent: a row whose Google match is untrusted drawn at another
business's door (only rows with both coordinates are placed, and the pipeline
publishes coordinates for trusted matches only); an unrated row coloured as if
it ranked; a page whose map failure takes the table down with it (the update
call is wrapped, like the chart); and a page pointing at a map file that isn't
there. Node tests skip without node.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.dashboard.jsharness import DASHBOARDS, DOCS, source

NODE = shutil.which("node")
MAP_JS = DOCS / "map.js"


def run(expr: str):
    if NODE is None:
        pytest.skip("node is not installed")
    script = (f"const M = require({json.dumps(str(MAP_JS))});\n"
              f"process.stdout.write(JSON.stringify({expr}));")
    out = subprocess.run([NODE, "-"], input=script, capture_output=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_only_rows_with_both_coordinates_are_placed():
    rows = [{"name": "a", "lat": 40.7, "lng": -73.9}, {"name": "b", "lat": None, "lng": None},
            {"name": "c", "lat": 40.7, "lng": None}, {"name": "d"}]
    assert run(f"M.onMap({json.dumps(rows)}).map(r => r.name)") == ["a"]


def test_one_row_is_shown_up_close_and_many_by_their_box():
    one = run('M.mapFit([{lat: 40.7, lng: -73.9}], "k")')
    assert one == {"key": "k", "center": [40.7, -73.9], "zoom": 16}
    many = run('M.mapFit([{lat: 40.7, lng: -73.9}, {lat: 40.8, lng: -74.0}], "k")')
    assert many["bounds"] == [[40.7, -74.0], [40.8, -73.9]]
    assert run('M.mapFit([], "k")') is None


@pytest.mark.parametrize("row,expected", [
    ({"composite_rating": 4.6, "rating_percentile": 95}, "top"),
    ({"composite_rating": 4.4, "rating_percentile": 80}, "high"),
    ({"composite_rating": 4.0, "rating_percentile": 10}, "rest"),
    ({"composite_rating": None, "rating_percentile": None}, "unrated"),
    ({"composite_rating": None, "rating_percentile": 0}, "unrated"),
    ({"composite_rating": 4.0, "rating_percentile": 10, "visited": True}, "visited"),
])
def test_dot_band(row, expected):
    assert run(f"M.band({json.dumps(row)})") == expected


def test_best_rows_draw_last_so_they_sit_on_top():
    rows = [{"name": "mid", "rating_percentile": 50}, {"name": "none", "rating_percentile": None},
            {"name": "best", "rating_percentile": 99}]
    assert run(f"M.drawOrder({json.dumps(rows)}).map(r => r.name)") == ["none", "mid", "best"]


def test_popup_never_states_an_unknown():
    t = run('M.popupText({name: "X", composite_rating: null, rating_percentile: null, min_price: null})')
    assert t["rating"].startswith("Unrated")
    assert t["price"] is None and t["hood"] is None and t["status"] is None
    t = run('M.popupText({name: "X", _hood: "Manhattan (Chelsea)", composite_rating: 4.512, rating_percentile: 92.4,'
            ' sources: "G+Y", min_price: 150, closed: true})')
    assert t["rating"] == "Composite 4.51 · top 8% of this list · G+Y"
    assert t["price"] == "$150" and t["status"] == "Closed"


def test_google_link_needs_a_place_id():
    assert run('M.googleUrl({name: "X", place_id: null})') is None
    url = run('M.googleUrl({name: "Sushi & Co", place_id: "ChIJabc"})')
    assert url == "https://www.google.com/maps/search/?api=1&query=Sushi%20%26%20Co&query_place_id=ChIJabc"


def test_subway_choice_keeps_only_its_lines_and_hides_all_on_off():
    sub = {"routes": {"1": {"name": "1", "color": "#e00"}, "A": {"name": "A", "color": "#00e"}},
           "lines": [{"route": "1", "path": []}, {"route": "A", "path": []}],
           "stations": [{"name": "S", "lat": 0, "lng": 0, "routes": ["1", "A"]}]}
    got = run(f'M.subwayLayer({json.dumps(sub)}, "123456")')
    assert [l["route"] for l in got["lines"]] == ["1"] and got["stations"][0]["label"] == "1"
    assert run(f'M.subwayLayer({json.dumps(sub)}, "off")') == {"lines": [], "stations": []}


@pytest.mark.parametrize("cuisine", DASHBOARDS)
def test_every_dashboard_loads_the_map_and_cannot_lose_its_table_to_it(cuisine):
    src = source(cuisine)
    assert re.search(r'<script src="\.\./map\.js\?v=\d+"></script>', src)
    assert re.search(r'<link rel="stylesheet" href="\.\./map\.css\?v=\d+">', src)
    for el_id in ("map-box", "map", "gmap", "map-card", "map-card-body", "map-card-close", "map-note",
                  "map-toggle", "subway", "near-me"):
        assert f'id="{el_id}"' in src, el_id
    assert "try { if (RANK_MAP) RANK_MAP.update(filtered," in src
    assert "try { RANK_MAP = globalThis.RankMap" in src


def test_the_files_the_map_loads_are_published():
    for rel in ("map.js", "map.css", "subway.json", "google-map.html", "google-map.js",
                "vendor/leaflet-1.9.4/leaflet.js", "vendor/leaflet-1.9.4/leaflet.css"):
        assert (DOCS / rel).is_file(), rel
