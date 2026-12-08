# New NYC cuisine lists are seeded from NYC Eats' places, not searched

**Status:** accepted 2026-12-08 (owner: "More rankings: fold into omakase").

## Context

Omakase and Italian were each built from a hand-researched list, then matched to Google one Text Search per name (`step2_fetch_ratings.py`, billed, inside the shared 950-per-SKU ledger). That is how wrong matches got in (ADR 0007), and it costs a call per row.

NYC Eats, the sibling guide, has already paid for ~15,000 NYC places. Each record in its committed `data/places.json` carries the Google name, `place_id`, rating, review count, coordinates, price level, business status and Google's own place `types`. A pizza, ramen, bagel or dim sum list is a filter over that file.

## Decision

`scripts/import_from_nyc_eats.py` builds pizza, ramen, bagels and dimsum from a local nyc-eats checkout with **no Google call**:

- **Who is on a list:** Google's own type, as the place's *primary* type (a bare `restaurant` primary does not count against it), or the cuisine named in the place's name. Dim sum takes the type anywhere in `types`, because Google rarely makes it primary. Then: operational, inside the NYC NTA boundaries, rated 4.2+ (NYC Eats' floor) on 50+ reviews.
- **The Google Reading** is copied into `ratings_cache.json` with its NYC Eats fetch date (`fetched_at`, `via`). Each row is pinned by `place_id` (ADR 0006), so a later `step2` refresh looks it up by id, never by name.
- **Names** stay the Google name. Two locations of one chain get the neighborhood, then the street, in parentheses; the Google name stays a prefix, so name similarity is 1.0 by containment and the match stays trusted (ADR 0007).
- **Yelp and Infatuation** caches start empty. These lists rank on Google alone until they are filled; the dashboards and landing page say so.
- The import rewrites `restaurants.json`, `ratings_cache.json` and the pins wholesale. A place the owner rules off goes in `EXCLUDED_PLACE_IDS`, or the next import restores it.

## Consequences

- Zero Google spend for 1,141 rows (877 pizza, 128 ramen, 48 bagels, 88 dim sum on 2026-12-08). Every row is a trusted match; no collisions.
- A list is only as wide as NYC Eats' discovery. Bagels is thin (48): NYC Eats searched for sit-down dinner, and most bagel shops are neither. A bagel theme in NYC Eats' discovery, then a re-import, is the free-tier way to widen it.
- Ratings are as fresh as NYC Eats' last monthly run. Re-run the import after it.
- With one source, the Composite rating is the Wilson-bounded Google rating. Corroboration (Infatuation via `step2b`, which needs a network that reaches theinfatuation.com) is what turns these into the same kind of list as Omakase and Italian.
