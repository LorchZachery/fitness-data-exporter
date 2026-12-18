"""Loose workout files: FIT (Garmin, Coros, Wahoo, Polar, Suunto, Zwift...), TCX (Fitbit website, Polar,
Google Fit) and GPX, plain or .gz. Each file is one workout. Files a source above already used are skipped.
"""
import fitkit as K
import tracks

LABEL = "Workout files"
SKIP = ("di-golf/",)   # Apple workout-routes/ are taken by the Apple reader when export.xml is there


def detect(bundle, opts):
    return [e for e in bundle.entries if tracks.is_track(e.name) and e.name not in opts["used"]
            and not any(s in e.name.lower() for s in SKIP)]


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    n = 0
    for e in entries:
        try:
            t = tracks.read_track(e.name, e.read())
        except Exception as err:
            data.note(LABEL, f"{e.base}: could not read ({err})")
            continue
        for msg in t["notes"]:
            data.note(LABEL, msg)
        if t.get("start") is None:
            data.note(LABEL, f"{e.base}: no start time; skipped")
            continue
        n += 1
        data.workouts.append(K.Workout(LABEL, K.from_utc(t["start"], tz), type=t.get("type") or "Workout",
                                       duration_s=t.get("duration_s"), moving_s=t.get("moving_s"),
                                       distance_m=t.get("distance_m"), calories=t.get("calories"),
                                       avg_hr=t.get("avg_hr"), max_hr=t.get("max_hr"), ascent_m=t.get("ascent_m"),
                                       route=t.get("doc") if opts["routes"] else None, file=e.base))
    data.source(LABEL, files=len(entries), kind="FIT / TCX / GPX files", time_zone=opts["tz_name"] or "UTC")
    if n and tz is None:
        data.note(LABEL, "Workout files store UTC times; start times are shown in UTC. Pass --tz (your zone) for "
                         "local times.")
