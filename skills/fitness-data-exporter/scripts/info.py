#!/usr/bin/env python3
"""Inspect fitness and health data exports: which app each one is from, the dates covered, and how many
days, workouts, GPS routes, sleeps and weigh-ins it holds. Changes nothing.

Reads Fitbit (Google Takeout or fitbit.com archive), Google Fit Takeout, Samsung Health, Garmin Connect,
Apple Health, Oura, WHOOP and Strava exports, plus loose FIT, TCX and GPX workout files. Pass the .zip as
downloaded, the unzipped folder, or files.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works with python3 -I too
import fitkit as K  # noqa: E402
import outputs as O  # noqa: E402


def main():
    p = K.parser(__doc__.split("\n\n")[0], "Example: python3 info.py ~/Downloads/takeout-20251227.zip\n"
                 "With no input it lists the likely exports in Downloads and Desktop.", nargs="*")
    args = p.parse_args()
    if not args.inputs:
        import find_files
        return find_files.main(["--json"] if args.json else [])
    start, until = K.dates(args)
    data, _ = K.load(args.inputs, tz=args.tz, routes=True)
    data.filter(start, until, [s.strip().lower() for s in args.source.split(",")] if args.source else None)
    u = K.Units(args.units)
    c = data.counts()
    types = O.by_type(data, u)
    steps = [(d, s) for (s, d), v in data.days.items() if v.get("steps")]
    if args.json:
        out = {"sources": [dict(info, **data.counts(label)) for label, info in data.sources.items()],
               "totals": c, "workout_types": [{"type": t, "count": n, "time": tm, "distance": dd}
                                              for t, n, tm, dd in types],
               "notes": data.notes, "units": args.units}
        print(json.dumps(out, indent=2, default=K.json_default))
        return 0
    print("# Fitness data export\n")
    print(O.sources_md(data) + "\n")
    print(f"**All sources:** {c['first'] or '?'} to {c['last'] or '?'}; {c['days']:,} days of activity data, "
          f"{c['workouts']:,} workouts ({c['routes']:,} with a GPS route), {c['sleeps']:,} sleeps, "
          f"{c['body']:,} weigh-ins.\n")
    if types:
        print("## Workouts by type\n")
        print(K.table(["Type", "Count", "Total time", f"Distance ({u.dist})"], types[:15]))
        if len(types) > 15:
            print(f"\n...and {len(types) - 15} more types.")
        print()
    overlap = {}
    for d, s in steps:
        overlap.setdefault(d, set()).add(s)
    both = sum(1 for v in overlap.values() if len(v) > 1)
    notes = O.notes_md(data)
    if notes or both:
        print("## Issues found\n")
        if notes:
            print(notes)
        if both:
            print(f"- {both:,} days have steps from more than one source. They are kept as separate rows "
                  "(one per source), never added together.")
        print()
    print("## Suggested next steps\n")
    print("- Spreadsheet of everything (daily, workouts, sleep, weight) plus GPX routes: "
          "`export.py INPUT --output fitness-export`")
    print("- Totals and averages by year, month or week: `summary.py INPUT --by month`")
    if c["routes"]:
        print(f"- {c['routes']:,} GPS routes can be saved as GPX for Strava, Garmin Connect or Komoot: "
              "`export.py INPUT --only routes`")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(K.run(main))
