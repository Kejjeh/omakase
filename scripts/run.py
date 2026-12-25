"""CLI: run the pipeline for one or all cuisines.

Usage:
  python scripts/run.py --cuisine omakase
  python scripts/run.py --cuisine italian --steps score,output
  python scripts/run.py --all
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import pipeline
from scripts.cuisines import _REGISTRY, get_cuisine


ALL_STEPS = ("score", "output")


def run(cuisine_name: str, steps: list[str], strict: bool = False) -> None:
    print(f"=== {cuisine_name} ===")
    cuisine = get_cuisine(cuisine_name)
    restaurants = pipeline.read(cuisine)
    print(f"  read: {len(restaurants)} restaurants")

    # A duplicate place_id is proof that a restaurant carries another business's
    # rating, coordinates and derived neighborhood. Report it every run rather
    # than leaving it to an ad-hoc script to notice.
    report = pipeline.collision_report(cuisine, restaurants)
    if report:
        print("  WARNING: " + report.replace("\n", "\n  "))
        if strict:
            raise SystemExit(
                f"{cuisine_name}: place_id collisions present and --strict was given."
            )

    scored: dict = {}
    if "score" in steps:
        # An untrusted Places match's rating belongs to another business, so it
        # is withheld from the blend (ADR 0007). Report it every run for the
        # same reason collisions are reported: a silent exclusion is as hard to
        # notice as the silent wrong rating it replaced.
        excluded = pipeline.excluded_readings(cuisine, restaurants)
        scored = pipeline.score_step(cuisine, restaurants)
        print(f"  scored: {len(scored)} restaurants")
        if excluded:
            by_reason: dict[str, int] = {}
            for reason in excluded.values():
                by_reason[reason] = by_reason.get(reason, 0) + 1
            breakdown = ", ".join(f"{n} {r}" for r, n in sorted(by_reason.items()))
            unrated = sorted(n for n in excluded if n not in scored)
            print(f"  excluded: {len(excluded)} untrusted Google reading(s) "
                  f"({breakdown})")
            if unrated:
                print(f"  no trusted source left for {len(unrated)}: "
                      + ", ".join(unrated))

    if "output" in steps:
        user_state = pipeline.load_user_state(cuisine)
        enriched = pipeline.enrich(cuisine, restaurants, scored, user_state)
        scored_path = pipeline.write_scored_json(cuisine, enriched)
        dash_path = pipeline.write_dashboard_data(cuisine, enriched)
        pipeline.write_landing_count(cuisine_name, len(enriched))
        xlsx_path = pipeline.write_excel(cuisine, enriched)
        print(f"  wrote: {scored_path}")
        print(f"  wrote: {dash_path}")
        print(f"  wrote: {xlsx_path}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cuisine", default="omakase", help="cuisine name (default: omakase)")
    p.add_argument("--all", action="store_true", help="run all registered cuisines")
    p.add_argument("--steps", default=",".join(ALL_STEPS),
                   help=f"comma-separated subset of {ALL_STEPS} (default: all)")
    p.add_argument("--strict", action="store_true",
                   help="exit non-zero on place_id collisions (for CI)")
    args = p.parse_args(argv)

    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    unknown = [s for s in steps if s not in ALL_STEPS]
    if unknown:
        p.error(f"unknown steps: {unknown}. valid: {ALL_STEPS}")

    cuisines = list(_REGISTRY) if args.all else [args.cuisine]
    for c in cuisines:
        run(c, steps, strict=args.strict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
