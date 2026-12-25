"""Cuisine lists seeded from NYC Eats' discovered places (ADR 0008).

pizza, ramen, bagels and dimsum share one shape: rows written by
scripts/import_from_nyc_eats.py, a Google Reading copied from NYC Eats, and Yelp
and Infatuation caches that start empty and fill the same way the italian ones
did. Their only difference is the name, so they share one class.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from scripts.sources import GoogleSource, InfatuationSource, YelpSource


class SeededCuisine:
    name = ""

    def __init__(self, data_dir: str | os.PathLike | None = None, research_dir: str | os.PathLike | None = None):
        root = Path(__file__).resolve().parents[1] / "data" / self.name
        self._data_dir = Path(data_dir) if data_dir else root
        research_root = Path(__file__).resolve().parents[2] / "research_input" / self.name
        self._research_dir = Path(research_dir) if research_dir else research_root
        self.sources = [
            GoogleSource(cache_path=str(self._data_dir / "ratings_cache.json")),
            YelpSource(cache_path=str(self._data_dir / "yelp_cache.json")),
            InfatuationSource(cache_path=str(self._data_dir / "infatuation_cache.json")),
        ]

    def read_restaurants(self) -> list[dict]:
        path = self._data_dir / "restaurants.json"
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def load_specialties(self) -> dict[str, dict]:
        merged: dict[str, dict] = {}
        if not self._research_dir.exists():
            return merged
        for f in sorted(self._research_dir.glob("*.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            for r in data if isinstance(data, list) else []:
                if isinstance(r, dict) and "name" in r:
                    merged.setdefault(r["name"], {}).update(r)
        return merged

    def dashboard_fields(self) -> list[str]:
        return [
            "name", "borough", "nta_name", "nta_code", "neighborhood_raw",
            "price_str", "min_price", "price_level", "address", "website",
            "raw_rating", "google_wilson", "review_count",
            "yelp_rating", "yelp_wilson", "yelp_count",
            "infatuation_rating", "infatuation_5",
            "composite_rating", "n_sources", "sources",
            "google_trusted", "excluded_sources",
            # The key the owner's other sites share (nyc-deals ADR 0003); published
            # only for a trusted Google match (pipeline.write_dashboard_data).
            "place_id",
            # Where the map puts the row; published only for a trusted Google match, like place_id.
            "lat", "lng",
            "visited", "friend_suggested",
            "subway_walk_min", "nearest_456",
            "value_score", "rating_percentile", "value_percentile",
            "subtype", "michelin",
            "closed", "closed_override", "temporarily_closed", "business_status",
            # The day its Google Reading was fetched; the page's masthead says how old the ratings are.
            "google_checked",
        ]


class PizzaCuisine(SeededCuisine):
    name = "pizza"


class RamenCuisine(SeededCuisine):
    name = "ramen"


class BagelsCuisine(SeededCuisine):
    name = "bagels"


class DimSumCuisine(SeededCuisine):
    name = "dimsum"
