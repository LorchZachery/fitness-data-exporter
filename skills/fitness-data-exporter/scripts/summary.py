#!/usr/bin/env python3
"""Totals and averages from fitness and health exports by year, month, week or day: steps per day,
distance, active minutes, resting heart rate, HRV, sleep, workouts and weight, one row per source.
Also lists personal bests and workouts by type. Changes nothing.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works with python3 -I too
import fitkit as K  # noqa: E402
import outputs as O  # noqa: E402


def main():
    p = K.parser(__doc__.split("\n\n")[0], "Example: python3 summary.py export.zip --by month --from 2025-01-01")
    p.add_argument("--by", choices=["year", "month", "week", "day"], default="year", help="period (default year)")
    args = p.parse_args()
    start, until = K.dates(args)
    data, _ = K.load(args.inputs, tz=args.tz, routes=False)
    data.filter(start, until, [s.strip().lower() for s in args.source.split(",")] if args.source else None)
    u = K.Units(args.units)
    rows = O.summarize(data, u, args.by)
    if args.json:
        print(json.dumps({"by": args.by, "units": args.units, "rows": rows,
                          "bests": [{"what": a, "value": b, "when": c} for a, b, c in O.bests(data, u)],
                          "workout_types": [{"type": t, "count": n, "time": tm, "distance": d}
                                            for t, n, tm, d in O.by_type(data, u)],
                          "notes": data.notes + [f"{k}: {n}" for k, v in data.sources.items() for n in v["notes"]]},
                         indent=2, default=K.json_default))
        return 0
    if not rows:
        print("No data in the chosen dates or sources.")
        return 0
    print(f"# Summary by {args.by}\n")
    print(O.summary_md(rows, u) + "\n")
    b = O.bests(data, u)
    if b:
        print("## Highlights\n")
        print(K.table(["", "Value", "When"], b) + "\n")
    t = O.by_type(data, u)
    if t:
        print("## Workouts by type\n")
        print(K.table(["Type", "Count", "Total time", f"Distance ({u.dist})"], t) + "\n")
    notes = O.notes_md(data)
    if notes:
        print("## Notes\n\n" + notes)
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(K.run(main))
