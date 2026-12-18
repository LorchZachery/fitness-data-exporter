"""Strava: Settings > My Account > Download or Delete Your Account > Request your archive. The zip has
activities.csv and activities/ with each activity's original file (.fit.gz, .gpx, .tcx.gz).

activities.csv repeats some headers: the first 'Distance' is in the display units (km or mi), the second
is meters. 'Activity Date' is UTC ('Jan 5, 2023, 3:04:05 PM'); --tz moves it to local time.
"""
import fitkit as K
import tracks

LABEL = "Strava"


def detect(bundle, opts):
    out = []
    for e in bundle.entries:
        if e.base.lower() == "activities.csv":
            h = e.head(800).decode("utf-8", "ignore")
            if "Activity Date" in h and "Activity Type" in h:
                out.append(e)
    return out


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    data.source(LABEL, files=len(entries), kind="Account archive", time_zone=opts["tz_name"] or "UTC")
    if tz is None:
        data.note(LABEL, "Strava's activities.csv has UTC times; they are shown in UTC. Pass --tz with your time "
                         "zone (for example --tz Europe/London) for local times.")
    by_name = {}
    for e in bundle.entries:
        if "/activities/" in "/" + e.name.lower() and tracks.is_track(e.name):
            by_name[e.name.lower().split("/activities/")[-1]] = e
            opts["used"].add(e.name)
    for e in entries:
        opts["used"].add(e.name)
        root = e.name[: -len(e.base)]
        head, rows = e.dicts()
        for r in rows:
            t = K.parse_dt(r.get("Activity Date"))
            if t is None:
                continue
            st = K.from_utc(t, tz)
            dist = K.num(r.get("Distance #2"))
            if dist is None and K.num(r.get("Distance")) is not None:
                dist = K.num(r.get("Distance")) * 1000.0
            w = K.Workout(LABEL, st, type=r.get("Activity Type") or "Workout", name=r.get("Activity Name") or None,
                          duration_s=K.num(r.get("Elapsed Time #2")) or K.num(r.get("Elapsed Time")),
                          moving_s=K.num(r.get("Moving Time")), distance_m=dist,
                          calories=K.num(r.get("Calories")) or None,
                          avg_hr=K.num(r.get("Average Heart Rate")) or None,
                          max_hr=K.num(r.get("Max Heart Rate #2")) or K.num(r.get("Max Heart Rate")) or None,
                          ascent_m=K.num(r.get("Elevation Gain")), id=r.get("Activity ID"))
            fn = (r.get("Filename") or "").strip()
            if fn and opts["routes"]:
                fe = by_name.get(fn.lower().split("activities/")[-1])
                if fe is None:
                    w.notes.append("activity file not in the input")
                else:
                    try:
                        tr = tracks.read_track(fe.name, fe.read())
                        w.route, w.file = tr.get("doc"), fe.base
                        w.avg_hr = w.avg_hr or tr.get("avg_hr")
                    except Exception as err:
                        w.notes.append(f"activity file unreadable ({err})")
            data.workouts.append(w)
