"""Seeding a cuisine list from NYC Eats' places (ADR 0008).

The bugs these prevent: a sushi bar on the ramen list because Google gave it a
secondary `ramen_restaurant` type; a Jersey City pizzeria on an NYC list; two
locations of one chain sharing a name, which collapses them into one row (rows
are keyed by name) and would also read as a place_id collision; and a renamed
chain row losing its trusted Google Reading because its name no longer matches.
"""
import json

import pytest

from scripts import import_from_nyc_eats as imp
from scripts.shared import paths, places

TIMES_SQ = (40.7580, -73.9855)
PARK_SLOPE = (40.6710, -73.9814)
WEST_VILLAGE = (40.7336, -74.0027)
JERSEY_CITY = (40.7178, -74.0431)


def place(pid, name, primary, types=(), at=TIMES_SQ, rating=4.5, reviews=500, status="OPERATIONAL", **kw):
    return {"place_id": pid, "name": name, "primary_type": primary, "types": [primary, *types, "restaurant"],
            "lat": at[0], "lng": at[1], "rating": rating, "reviews": reviews, "business_status": status,
            "address": kw.pop("address", "1 Main St, New York, NY 10001, USA"), "fetched_at": "2026-11-09T20:05:10Z",
            "price_level": kw.pop("price_level", 1), **kw}


def run(cuisine, *ps, awards=None):
    return imp.select(cuisine, {p["place_id"]: p for p in ps}, awards or {})


def names(rows):
    return sorted(r["name"] for r in rows)


def test_a_secondary_cuisine_type_does_not_put_a_sushi_bar_on_the_ramen_list():
    rows, *_ = run("ramen",
                   place("a", "Ramen Shop", "ramen_restaurant"),
                   place("b", "Sushi & Co", "japanese_restaurant", types=["ramen_restaurant"]),
                   place("c", "IPPUDO NY", "restaurant", types=["ramen_restaurant"]))
    # A bare "restaurant" primary type says nothing, so the cuisine type stands.
    assert names(rows) == ["IPPUDO NY", "Ramen Shop"]


def test_the_name_admits_a_place_google_typed_as_something_else():
    rows, *_ = run("pizza", place("a", "Joe's Pizza", "fast_food_restaurant"),
                   place("b", "Pizzazz Salon", "fast_food_restaurant"))
    assert names(rows) == ["Joe's Pizza"]  # whole words only


def test_dim_sum_takes_any_type_because_google_rarely_makes_it_primary():
    rows, *_ = run("dimsum", place("a", "Golden Hall", "cantonese_restaurant", types=["dim_sum_restaurant"]))
    assert names(rows) == ["Golden Hall"]


@pytest.mark.parametrize("kw, reason", [
    ({"at": JERSEY_CITY}, "outside NYC"),
    ({"status": "CLOSED_PERMANENTLY"}, "not operational"),
    ({"rating": 4.1}, "rated under 4.2"),
    ({"reviews": 49}, "under 50 reviews"),
    ({"rating": None}, "no Google rating"),
])
def test_each_place_left_out_is_counted_under_its_reason(kw, reason):
    rows, _, _, report = run("pizza", place("a", "A Pizza", "pizza_restaurant", **kw))
    assert rows == [] and report[reason] == 1 and report["qualifying"] == 1


def test_an_owner_exclusion_survives_a_reimport(monkeypatch):
    monkeypatch.setitem(imp.EXCLUDED_PLACE_IDS, "pizza", {"a"})
    rows, _, _, report = run("pizza", place("a", "A Pizza", "pizza_restaurant"))
    assert rows == [] and report["excluded by the owner"] == 1


def test_two_locations_of_a_chain_get_distinct_names_that_stay_trusted():
    rows, cache, pins, _ = run(
        "pizza",
        place("a", "2 Bros Pizza", "pizza_restaurant", at=TIMES_SQ),
        place("b", "2 Bros Pizza", "pizza_restaurant", at=PARK_SLOPE),
        place("c", "2 Bros Pizza", "pizza_restaurant", at=TIMES_SQ, address="9 Other St, New York, NY"),
        place("d", "Lucali", "pizza_restaurant", at=PARK_SLOPE))
    got = names(rows)
    assert len(set(got)) == 4 and "Lucali" in got
    assert "2 Bros Pizza (9 Other St)" in got and "2 Bros Pizza (1 Main St)" in got
    assert any(n.startswith("2 Bros Pizza (Park Slope") for n in got)
    assert places.colliding_place_ids(cache) == set()
    for n in got:
        assert places.trust_reason(n, cache[n]) is None
        assert pins[n]["place_id"] == cache[n]["place_id"] and pins[n]["note"]


def test_the_google_reading_is_copied_not_fetched():
    rows, cache, _, _ = run("pizza", place("a", "Lucali", "pizza_restaurant", at=PARK_SLOPE, rating=4.7, reviews=3000))
    e = cache["Lucali"]
    assert (e["rating"], e["review_count"], e["place_id"], e["google_name"]) == (4.7, 3000, "a", "Lucali")
    assert e["via"] == "nyc-eats data/places.json" and e["fetched_at"].startswith("2026-11-09")
    assert rows[0]["price_str"] == "$" and rows[0]["min_price"] is None  # a price level is not dollars


@pytest.mark.parametrize("awards, want", [
    (["Michelin recommended 2025"], "recommended"),
    (["Bib Gourmand 2025", "Michelin recommended 2024"], "bib-gourmand"),
    (["Michelin ★★ 2025", "Michelin ★ 2021"], "2-star"),
    (["James Beard semifinalist 2026"], None),
    ([], None),
])
def test_michelin_comes_from_nyc_eats_awards(awards, want):
    assert imp.michelin_from_awards(awards) == want


def reading(pid, google_name, rating=4.5, reviews=100, **kw):
    return {"place_id": pid, "google_name": google_name, "rating": rating, "review_count": reviews,
            "address": "1 Main St", "business_status": "OPERATIONAL", **kw}


def test_a_researched_list_gets_the_newer_reading_and_nothing_else_moves():
    """The omakase and italian ratings stood still from July: only a billed fetch could move them,
    while NYC Eats already held November's for the same place_ids."""
    cache = {"Sushi A": reading("a", "Sushi A", lat=1.0), "Gone Elsewhere": reading("z", "Gone Elsewhere")}
    eats = {"a": place("a", "Sushi A NYC", "sushi_restaurant", rating=4.7, reviews=180, status="CLOSED_TEMPORARILY")}
    out, report = imp.newer_readings(cache, set(cache), eats)
    assert out["Sushi A"] == {"place_id": "a", "google_name": "Sushi A NYC", "rating": 4.7, "review_count": 180,
                              "address": "1 Main St", "lat": 1.0, "business_status": "CLOSED_TEMPORARILY",
                              "fetched_at": "2026-11-09T20:05:10Z", "via": "nyc-eats data/places.json"}
    assert out["Gone Elsewhere"] == cache["Gone Elsewhere"]
    assert report == {"refreshed": 1, "not in NYC Eats": 1}


@pytest.mark.parametrize("entry, theirs, why", [
    (reading("a", "Some Nail Salon"), {}, "no trusted Google match"),
    (reading("a", "Sushi A"), {"name": "Blue Bottle Coffee"}, "renamed at Google (left alone)"),
    (reading("a", "Sushi A"), {"rating": None}, "no Google rating in NYC Eats"),
    (reading("a", "Sushi A", fetched_at="2026-12-01T00:00:00Z"), {}, "already as new"),
])
def test_a_reading_that_might_not_be_ours_or_is_not_newer_is_left_alone(entry, theirs, why):
    p = place("a", theirs.pop("name", "Sushi A"), "sushi_restaurant", **theirs)
    out, report = imp.newer_readings({"Sushi A": entry}, {"Sushi A"}, {"a": p})
    assert out == {"Sushi A": entry} and report == {why: 1}


def test_a_shared_place_id_is_not_refreshed():
    cache = {"Sushi A": reading("a", "Sushi A"), "Sushi A Uptown": reading("a", "Sushi A")}
    out, report = imp.newer_readings(cache, set(cache), {"a": place("a", "Sushi A", "sushi_restaurant", rating=4.9)})
    assert out == cache and report == {"no trusted Google match": 2}


def test_every_seeded_cuisine_is_registered_everywhere_a_cuisine_must_be():
    from scripts.cuisines import get_cuisine
    from scripts.shared.cities import NEW_YORK, city_for
    from scripts import step2_fetch_ratings
    for c in imp.SELECTION:
        assert c in paths.CUISINES
        assert city_for(c) is NEW_YORK
        assert get_cuisine(c).name == c
        assert c in step2_fetch_ratings.SEARCH_TYPE_BY_CUISINE


@pytest.mark.parametrize("cuisine", sorted(imp.SELECTION))
def test_the_committed_list_is_all_trusted_with_no_collisions(cuisine):
    d = paths.data_dir(cuisine)
    rows = json.loads((d / "restaurants.json").read_text(encoding="utf-8"))
    cache = json.loads((d / "ratings_cache.json").read_text(encoding="utf-8"))
    assert len({r["name"] for r in rows}) == len(rows)
    assert places.colliding_place_ids(cache, {r["name"] for r in rows}) == set()
    assert all(places.trust_reason(r["name"], cache.get(r["name"])) is None for r in rows)


def test_a_list_that_would_lose_a_fifth_of_its_rows_is_not_written(tmp_path, monkeypatch):
    """The import runs by itself every week: a broken NYC Eats file must not empty a published list."""
    eats, lists = tmp_path / "eats", tmp_path / "scripts" / "data" / "ramen"
    (eats / "data").mkdir(parents=True)
    lists.mkdir(parents=True)
    one = place("a", "Ramen Shop", "ramen_restaurant")
    (eats / "data" / "places.json").write_text(json.dumps({"a": one}))
    (lists / "restaurants.json").write_text(json.dumps([{"name": str(i)} for i in range(10)]))
    monkeypatch.setattr(imp, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="shrink from 10 to 1"):
        imp.run("ramen", eats, dry_run=False)
    assert len(json.loads((lists / "restaurants.json").read_text())) == 10
