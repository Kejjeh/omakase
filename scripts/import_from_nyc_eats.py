"""Seed or refresh a cuisine list from NYC Eats' discovered places, with no Google call.

Usage:
  python scripts/import_from_nyc_eats.py --cuisine pizza [--eats ../nyc-eats] [--dry-run]
  python scripts/import_from_nyc_eats.py --all

NYC Eats (a sibling repo) has already paid Google for ~15,000 NYC places: each
record in its committed `data/places.json` carries the Places name, place_id,
rating, review count, coordinates, price level, business status and Google's
own `types` (`pizza_restaurant`, `ramen_restaurant`, `bagel_shop`, ...). A new
cuisine list here is a filter over that file, so it costs nothing (ADR 0008).

What this writes, per cuisine, under scripts/data/<cuisine>/:
  restaurants.json        the rows, keyed by name like every other cuisine
  ratings_cache.json      the Google Reading, copied from NYC Eats with its fetch date
  place_id_overrides.json a pin per row, so a later step2 refresh looks the place up
                          by id instead of searching a name (ADR 0006)
  yelp_cache.json, infatuation_cache.json   created empty if missing, never overwritten

restaurants.json, ratings_cache.json and the pins are rewritten wholesale on each
import: they are a projection of NYC Eats' file, not hand-curated. A row the owner
wants gone goes in EXCLUDED_PLACE_IDS, or a re-import brings it back.

The researched lists (REFRESHED: omakase, italian) keep their rows, names and pins. For
them only the Google Reading is brought up to date, in ratings_cache.json, and only where
NYC Eats holds a newer one for the very place_id we already trust (`newer_readings`).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.shared import geo  # noqa: E402
from scripts.shared.cities import region_for  # noqa: E402
from scripts.shared.places import colliding_place_ids, is_trustworthy  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# Which NYC Eats places belong on each list, by Google's own place types.
# With `primary_only`, the type must be the place's *primary* type: Google adds
# `ramen_restaurant` to a yakiniku house and `pizza_restaurant` to a fine-dining
# Italian room that serves one pie, and those are not what a ramen or pizza list
# is about. A primary type that says nothing ("restaurant", the IPPUDO NY
# flagship's) does not count against a place, so `generic_primary` lets the
# cuisine type stand when it is all Google said. Dim sum is the exception: Google almost never makes it primary (20
# of 117), and the Cantonese halls that serve it are the list. `name_words`
# also admits a place whose name says it outright ("... Pizzeria").
SELECTION = {
    "pizza": {"label": "Pizza", "types": {"pizza_restaurant"}, "primary_only": True,
              "generic_primary": {"restaurant"},
              "name_words": ("pizza", "pizzeria")},
    "ramen": {"label": "Ramen", "types": {"ramen_restaurant"}, "primary_only": True,
              "generic_primary": {"restaurant", "noodle_shop"},
              "name_words": ("ramen",)},
    "bagels": {"label": "Bagels", "types": {"bagel_shop"}, "primary_only": True,
               "generic_primary": {"restaurant"},
               "name_words": ("bagel", "bagels")},
    "dimsum": {"label": "Dim Sum", "types": {"dim_sum_restaurant"}, "primary_only": False,
               "generic_primary": set(),
               "name_words": ("dim sum",)},
}

# Researched lists whose Google Readings are refreshed; who is on them is decided elsewhere.
REFRESHED = ("italian", "omakase")

# The bar a place must clear to be ranked at all. NYC Eats' own floor is 4.2;
# the review floor keeps a 5.0 from nine reviews off a "best of" list (the
# Wilson bound would sink it anyway, but it would still be a row to scroll past).
MIN_RATING = 4.2
MIN_REVIEWS = 50

# Places the owner has ruled off a list. A re-import would otherwise restore them.
EXCLUDED_PLACE_IDS: dict[str, set[str]] = {c: set() for c in SELECTION}

PRICE_LEVEL = {1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}

# NYC Eats' award badges ("Michelin ★ 2025") -> the italian list's vocabulary.
_MICHELIN = (("★★★", "3-star"), ("★★", "2-star"), ("★", "1-star"),
             ("Bib Gourmand", "bib-gourmand"), ("Michelin recommended", "recommended"))


def michelin_from_awards(awards: list[str] | None) -> str | None:
    best = None
    order = [v for _, v in _MICHELIN]
    for a in awards or []:
        for needle, value in _MICHELIN:
            if needle in a and (a.startswith("Michelin") or needle == "Bib Gourmand"):
                if best is None or order.index(value) < order.index(best):
                    best = value
                break
    return best


def qualifies(place: dict, rule: dict) -> bool:
    types = set(place.get("types") or [])
    if rule["primary_only"] and place.get("primary_type") not in rule["generic_primary"]:
        types = {place.get("primary_type")}
    if types & rule["types"]:
        return True
    name = (place.get("name") or "").lower()
    return any(re.search(rf"\b{re.escape(w)}\b", name) for w in rule["name_words"])


def leave_out_reason(place: dict, area) -> str | None:
    """Why a qualifying place is not ranked, or None. Checked in this order so a
    report counts each place once, under its most basic reason."""
    if place.get("business_status") != "OPERATIONAL":
        return "not operational"
    if area is None:
        return "outside NYC"
    if place.get("rating") is None or place.get("reviews") is None:
        return "no Google rating"
    if place["rating"] < MIN_RATING:
        return f"rated under {MIN_RATING}"
    if place["reviews"] < MIN_REVIEWS:
        return f"under {MIN_REVIEWS} reviews"
    return None


def unique_names(places: list[tuple[dict, "geo.Area"]]) -> dict[str, str]:
    """place_id -> the row name. Rows are keyed by name, so two locations of one
    chain need different names: add the neighborhood, then the street address.
    The Google name stays a prefix, so name similarity still scores 1.0 by
    containment and the match stays trusted (shared/places.py)."""
    by_name: dict[str, list] = {}
    for p, area in places:
        by_name.setdefault(p["name"].strip(), []).append((p, area))
    out: dict[str, str] = {}
    for name, group in by_name.items():
        if len(group) == 1:
            out[group[0][0]["place_id"]] = name
            continue
        hood_counts = Counter(a.name for _, a in group)
        for p, area in group:
            if hood_counts[area.name] == 1:
                out[p["place_id"]] = f"{name} ({area.name})"
            else:
                street = (p.get("address") or "").split(",")[0].strip() or p["place_id"][-6:]
                out[p["place_id"]] = f"{name} ({street})"
    return out


def select(cuisine: str, places: dict, awards_by_id: dict) -> tuple[list[dict], dict, dict, Counter]:
    rule = SELECTION[cuisine]
    region = region_for(cuisine)
    report: Counter = Counter()
    kept: list[tuple[dict, geo.Area]] = []
    for p in places.values():
        if not qualifies(p, rule):
            continue
        report["qualifying"] += 1
        if p["place_id"] in EXCLUDED_PLACE_IDS[cuisine]:
            report["excluded by the owner"] += 1
            continue
        area = geo.lookup(p.get("lat"), p.get("lng"), region)
        reason = leave_out_reason(p, area)
        if reason:
            report[reason] += 1
            continue
        kept.append((p, area))
    names = unique_names(kept)
    kept.sort(key=lambda pa: names[pa[0]["place_id"]].casefold())

    rows, cache, pins = [], {}, {}
    for p, area in kept:
        pid, name = p["place_id"], names[p["place_id"]]
        level = PRICE_LEVEL.get(p.get("price_level"))
        rows.append({
            "name": name,
            "neighborhood": f"{area.borough} ({area.name})",
            "address": (p.get("address") or "").split(", NY")[0] or None,
            "price_str": level or "Unlisted",
            "price_level": level,
            "min_price": None,  # Google gives a price level, not dollars per person
            "subtype": rule["label"],
            "michelin": michelin_from_awards(awards_by_id.get(pid)),
            "website": p.get("website"),
            "google_types": [t for t in (p.get("types") or []) if t.endswith(("_restaurant", "_shop"))],
        })
        cache[name] = {
            "rating": p["rating"],
            "review_count": p["reviews"],
            "google_name": p["name"],
            "address": p.get("address") or "",
            "lat": p.get("lat"),
            "lng": p.get("lng"),
            "place_id": pid,
            "business_status": p.get("business_status"),
            "fetched_at": p.get("fetched_at"),
            "via": "nyc-eats data/places.json",
        }
        pins[name] = {"place_id": pid,
                      "note": f"From NYC Eats' discovery ({(p.get('fetched_at') or '')[:10]}); Google listing '{p['name']}'."}
        report["ranked"] += 1
    return rows, cache, pins, report


def newer_readings(cache: dict, names: set[str], places: dict) -> tuple[dict, Counter]:
    """The Google cache with each trusted match's Reading replaced by NYC Eats' newer one.

    Matched by place_id alone, so this can never move a restaurant onto another business.
    Skipped: a match we don't trust (its place_id is somebody else's), and a listing whose
    name at Google no longer matches ours, because that id may have a new owner.
    An undated entry counts as older.
    """
    colliding = colliding_place_ids(cache, names)
    out, report = dict(cache), Counter()
    for name in sorted(names):
        entry = cache.get(name)
        if not is_trustworthy(name, entry, colliding):
            report["no trusted Google match"] += 1
            continue
        p = places.get(entry["place_id"])
        if p is None:
            report["not in NYC Eats"] += 1
        elif p.get("rating") is None or p.get("reviews") is None:
            report["no Google rating in NYC Eats"] += 1
        elif (p.get("fetched_at") or "") <= (entry.get("fetched_at") or ""):
            report["already as new"] += 1
        elif not is_trustworthy(name, {**entry, "google_name": p["name"]}):
            report["renamed at Google (left alone)"] += 1
        else:
            out[name] = {**entry, "rating": p["rating"], "review_count": p["reviews"], "google_name": p["name"],
                         "business_status": p.get("business_status") or entry.get("business_status"),
                         "fetched_at": p["fetched_at"], "via": "nyc-eats data/places.json"}
            report["refreshed"] += 1
    return out, report


def refresh_readings(cuisine: str, eats: Path, dry_run: bool) -> Counter:
    d = ROOT / "scripts" / "data" / cuisine
    places = json.loads((eats / "data" / "places.json").read_text(encoding="utf-8"))
    names = {r["name"] for r in json.loads((d / "restaurants.json").read_text(encoding="utf-8"))}
    cache = json.loads((d / "ratings_cache.json").read_text(encoding="utf-8"))
    cache, report = newer_readings(cache, names, places)
    print(f"{cuisine}: " + ", ".join(f"{k} {v}" for k, v in report.most_common()))
    if not dry_run:
        _write(d / "ratings_cache.json", cache)
    return report


def _write(path: Path, data, *, only_if_missing: bool = False) -> None:
    if only_if_missing and path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


PINS_README = [
    "Hand-pinned Google Places matches (ADR 0006). For this list they are written by",
    "scripts/import_from_nyc_eats.py from NYC Eats' discovered places (ADR 0008), so a",
    "step2 refresh looks each place up by id rather than searching its name.",
    "Regenerated on every import: do not hand-edit; rule a row off with EXCLUDED_PLACE_IDS.",
]


def run(cuisine: str, eats: Path, dry_run: bool) -> Counter:
    places = json.loads((eats / "data" / "places.json").read_text(encoding="utf-8"))
    published = eats / "docs" / "data" / "restaurants.json"
    awards = {}
    if published.exists():
        awards = {r["id"]: r.get("awards") for r in json.loads(published.read_text(encoding="utf-8"))["restaurants"]}
    rows, cache, pins, report = select(cuisine, places, awards)
    print(f"{cuisine}: " + ", ".join(f"{k} {v}" for k, v in report.most_common()))
    if not dry_run:
        d = ROOT / "scripts" / "data" / cuisine
        before = len(json.loads((d / "restaurants.json").read_text(encoding="utf-8"))) if (d / "restaurants.json").exists() else 0
        if len(rows) < 0.8 * before:
            raise SystemExit(f"{cuisine} would shrink from {before} to {len(rows)} rows; nothing written for it. "
                             "Check NYC Eats' data/places.json before publishing a thinner list.")
        _write(d / "restaurants.json", rows)
        _write(d / "ratings_cache.json", cache)
        _write(d / "place_id_overrides.json", {"_README": PINS_README, **pins})
        _write(d / "yelp_cache.json", {}, only_if_missing=True)
        _write(d / "infatuation_cache.json", {}, only_if_missing=True)
        _write(d / "user_state.json", {}, only_if_missing=True)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--cuisine", choices=sorted((*SELECTION, *REFRESHED)))
    g.add_argument("--all", action="store_true")
    ap.add_argument("--eats", type=Path, default=ROOT.parent / "nyc-eats",
                    help="a local nyc-eats checkout (default: ../nyc-eats)")
    ap.add_argument("--dry-run", action="store_true", help="print the counts, write nothing")
    args = ap.parse_args(argv)
    if not (args.eats / "data" / "places.json").exists():
        raise SystemExit(f"No data/places.json under {args.eats}; pass --eats <nyc-eats checkout>.")
    for c in (sorted((*SELECTION, *REFRESHED)) if args.all else [args.cuisine]):
        (refresh_readings if c in REFRESHED else run)(c, args.eats, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
