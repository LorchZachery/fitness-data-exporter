#!/usr/bin/env python3
"""Export fitness and health data to clean spreadsheets and GPX routes: daily.csv (steps, distance,
calories, heart rate, sleep), workouts.csv, sleep.csv, body.csv (weight), summary_by_month.csv, one
Excel workbook with a tab for each, routes/*.gpx for every workout with GPS, and report.md.

Use it to keep your history before leaving an app, move workouts to Strava, Garmin Connect or Komoot,
or open years of tracker data in Excel or Google Sheets. Never changes the input.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works with python3 -I too
import fitkit as K  # noqa: E402
import outputs as O  # noqa: E402
import tablekit  # noqa: E402
import tracks  # noqa: E402

PARTS = ("daily", "workouts", "sleep", "body", "summary", "xlsx", "routes", "report")


def main():
    p = K.parser(__doc__.split("\n\n")[0],
                 "Examples:\n  python3 export.py takeout.zip --output fitness-export\n"
                 "  python3 export.py export.zip --only routes --from 2025-01-01\n"
                 "  python3 export.py samsunghealth_folder --units imperial --tz America/Chicago")
    p.add_argument("--output", "-o", default="fitness-export", help="output folder (default fitness-export)")
    p.add_argument("--only", help="comma list of: " + ", ".join(PARTS) + " (default: all)")
    p.add_argument("--no-routes", action="store_true", help="don't write GPX files")
    p.add_argument("--overwrite", action="store_true", help="replace files already in the output folder")
    args = p.parse_args()
    start, until = K.dates(args)
    only = set(PARTS)
    if args.only:
        only = {x.strip().lower() for x in args.only.split(",") if x.strip()}
        bad = only - set(PARTS)
        if bad:
            raise K.FitError(f"--only: unknown part(s) {', '.join(sorted(bad))}; choose from {', '.join(PARTS)}")
    if args.no_routes:
        only.discard("routes")
    out = os.path.abspath(os.path.expanduser(args.output))
    for inp in args.inputs:
        if os.path.abspath(os.path.expanduser(inp)) == out:
            raise K.FitError("--output must not be the input folder")
    data, _ = K.load(args.inputs, tz=args.tz, routes="routes" in only)
    data.filter(start, until, [s.strip().lower() for s in args.source.split(",")] if args.source else None)
    u = K.Units(args.units)
    if not any(data.counts().get(k) for k in ("days", "workouts", "sleeps", "body")):
        raise K.FitError("nothing to export in the chosen dates or sources")

    tables = {}
    want = set(only)
    if "xlsx" in only and not only & {"daily", "workouts", "sleep", "body", "summary"}:
        want |= {"daily", "workouts", "sleep", "body", "summary"}   # --only xlsx: a full workbook, no CSVs
    if "daily" in want:
        tables["daily"] = O.daily_table(data, u)
    route_files = {}
    if "routes" in only:
        used = set()
        for i, w in enumerate(data.workouts):
            if w.route is None:
                continue
            base = f"{w.start:%Y-%m-%d_%H%M}_{_slug(w.type)}"
            name, n = base + ".gpx", 2
            while name in used:
                name, n = f"{base}_{n}.gpx", n + 1
            used.add(name)
            route_files[i] = "routes/" + name
    if "workouts" in want:
        tables["workouts"] = O.workouts_table(data, u, route_files)
    if "sleep" in want:
        tables["sleep"] = O.sleep_table(data)
    if "body" in want:
        tables["body"] = O.body_table(data, u)
    month = O.summarize(data, u, "month")
    if "summary" in want:
        cols = [(k, h.format(d=u.dist, w=u.weight)) for k, h in O.SUMMARY_COLS]
        tables["summary_by_month"] = O._keep([h for _, h in cols], [[r.get(k) for k, _ in cols] for r in month])

    csvs = {k: v for k, v in tables.items() if v[1] and k.split("_")[0] in only}
    files = [f"{k}.csv" for k in csvs]
    if "xlsx" in only:
        files.append("fitness-data.xlsx")
    if "report" in only:
        files.append("report.md")
    files += list(route_files.values())
    clash = [f for f in files if os.path.exists(os.path.join(out, f))]
    if clash and not args.overwrite:
        raise K.FitError(f"{len(clash)} file(s) already exist in {out} (e.g. {clash[0]}); use --overwrite or "
                         "another --output folder")
    os.makedirs(out, exist_ok=True)
    made = []
    for k, (h, rows) in csvs.items():
        tablekit.write_csv(os.path.join(out, f"{k}.csv"), h, rows)
        made.append((f"{k}.csv", len(rows)))
    if "xlsx" in only:
        sheets = []
        names = {"summary_by_month": "By month", "daily": "Daily", "workouts": "Workouts", "sleep": "Sleep", "body": "Weight"}
        for k in ("summary_by_month", "daily", "workouts", "sleep", "body"):
            if k in tables and tables[k][1]:
                h, rows = tables[k]
                sheets.append((names[k], h, rows, [max(10, min(28, len(x) + 2)) for x in h]))
        sheets.append(("About", ["Item", "Value"], _about(data, u, args)))
        tablekit.write_xlsx(os.path.join(out, "fitness-data.xlsx"), sheets)
        made.append(("fitness-data.xlsx", len(sheets)))
    if route_files:
        os.makedirs(os.path.join(out, "routes"), exist_ok=True)
        for i, rel in route_files.items():
            w = data.workouts[i]
            tracks.write_gpx(w.route, os.path.join(out, rel), name=f"{w.type} {w.start:%Y-%m-%d %H:%M}",
                             wtype=w.type)
        made.append(("routes/", len(route_files)))
        old = sorted(set(os.listdir(os.path.join(out, "routes"))) - {r[len("routes/"):] for r in route_files.values()})
        if old:   # left from an earlier run; not deleted, so nothing of the user's is lost
            data.notes.append(f"{len(old)} older file(s) in routes/ are not from this run (e.g. {old[0]}); "
                              "move them away if you upload the whole folder.")
    report = _report(data, u, month, made)
    if "report" in only:
        with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
            f.write(report)
    if args.json:
        print(json.dumps({"output": out, "files": [{"file": f, "rows": n} for f, n in made],
                          "totals": data.counts(), "notes": data.notes + [f"{k}: {n}" for k, v in data.sources.items()
                                                                          for n in v["notes"]]},
                         indent=2, default=K.json_default))
    else:
        print(f"**Done:** wrote {len(made)} output(s) to `{out}`\n")
        print(K.table(["File", "Rows / files"], [(f, f"{n:,}") for f, n in made]) + "\n")
        print(report.split("\n", 2)[2] if report.startswith("# ") else report)
    return 0


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "workout").lower()).strip("-")[:30] or "workout"


def _about(data, u, args):
    rows = [("Made by", "fitness-data-exporter (Lorch Labs), free agent skill"), ("Units", f"{u.dist}, {u.weight}")]
    for label, info in data.sources.items():
        c = data.counts(label)
        rows.append((label, f"{info.get('kind', '')}: {c['first']} to {c['last']}; time zone "
                            f"{info.get('time_zone', 'own offsets')}"))
    rows.append(("Steps from two sources", "kept as separate rows (Source column), never added together"))
    for n in data.notes:
        rows.append(("Note", n))
    for label, info in data.sources.items():
        for n in info.get("notes", []):
            rows.append((f"Note ({label})", n))
    return rows


def _report(data, u, month, made):
    year = O.summarize(data, u, "year")
    lines = ["# Fitness data report", "", "## Sources", "", O.sources_md(data), "", "## By year", "",
             O.summary_md(year, u), ""]
    b = O.bests(data, u)
    if b:
        lines += ["## Highlights", "", K.table(["", "Value", "When"], b), ""]
    t = O.by_type(data, u)
    if t:
        lines += ["## Workouts by type", "", K.table(["Type", "Count", "Total time", f"Distance ({u.dist})"], t[:20]), ""]
    notes = O.notes_md(data)
    if notes:
        lines += ["## Notes", "", notes, ""]
    return "\n".join(lines)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(K.run(main))
