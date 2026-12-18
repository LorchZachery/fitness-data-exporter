"""Google Fit: Google Takeout > Fit. Folders:
- Daily activity metrics/Daily activity metrics.csv (one row per day; older Takeouts:
  Daily Aggregations/Daily Summaries.csv). Steps, distance (m), calories, move minutes, heart points,
  heart rate and weight.
- All Sessions/*.json: one workout per file, times in UTC; the file name carries the local offset
  (2024-03-31T06_59_00+05_30_WALKING.json).
- Activities/*.tcx: workouts with GPS and heart rate (file name has the local offset too).
"""
import datetime as dt
import re

import fitkit as K
import tracks

LABEL = "Google Fit"
DAILY_RX = re.compile(r"(^|/)(daily activity metrics\.csv|daily summaries\.csv)$", re.I)
SESSION_RX = re.compile(r"(^|/)all sessions/[^/]+\.json$", re.I)
TCX_RX = re.compile(r"(^|/)fit/activities/(.+/)?[^/]+\.tcx$", re.I)
TYPE_RX = re.compile(r"_PT[\dHMS.]+_(.+)\.tcx$", re.I)
NAME_RX = re.compile(r"(\d{4}-\d{2}-\d{2})T(\d{2})_(\d{2})_(\d{2})(?:\.\d+)?([+-]\d{2})_(\d{2})")
NICE = {"walking": "Walking", "running": "Running", "biking": "Cycling", "in_vehicle": "Driving",
        "strength_training": "Strength training", "yoga": "Yoga", "hiking": "Hiking", "swimming": "Swimming",
        "elliptical": "Elliptical", "treadmill": "Treadmill"}


def detect(bundle, opts):
    hits = [e for e in bundle.entries if DAILY_RX.search(e.name) or SESSION_RX.search(e.name)
            or TCX_RX.search(e.name)]
    hits = [e for e in hits if "stress daily summaries" not in e.name.lower()]
    return hits


def _offset(name):
    m = NAME_RX.search(name)
    return K.get_tz(f"{m.group(5)}:{m.group(6)}") if m else None


def _pretty(a):
    a = (a or "").lower()
    return NICE.get(a) or a.replace("_", " ").replace(".", " ").strip().capitalize() or "Workout"


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    data.source(LABEL, files=len(entries), kind="Google Takeout")
    for e in entries:
        opts["used"].add(e.name)
    for e in [x for x in entries if DAILY_RX.search(x.name)]:
        if "daily summaries" in e.name.lower() and any("daily activity metrics.csv" in x.name.lower() for x in entries):
            continue
        for r in e.dicts()[1]:
            d = K.parse_date(r.get("Date"))
            if not d:
                continue
            data.set_day(LABEL, d, steps=r.get("Step count"), distance_m=r.get("Distance (m)"),
                         calories_total=r.get("Calories (kcal)"), active_min=r.get("Move Minutes count"))
            w = K.num(r.get("Average weight (kg)"))
            if w:
                data.body.append(K.Body(LABEL, dt.datetime.combine(d, dt.time(12)), weight_kg=w))
    sessions = []
    for e in [x for x in entries if SESSION_RX.search(x.name)]:
        try:
            s = e.json()
        except K.FitError as err:
            data.note(LABEL, str(err))
            continue
        if not isinstance(s, dict):
            continue
        off = tz or _offset(e.base)
        st, en = K.parse_dt(s.get("startTime")), K.parse_dt(s.get("endTime"))
        if st is None:
            continue
        agg = {a.get("metricName"): a.get("floatValue", a.get("intValue")) for a in s.get("aggregate") or []}
        act = s.get("fitnessActivity")
        if act in ("sleep", "sleep.light", "sleep.deep", "sleep.rem", "sleep.awake"):
            stt, enn = K.local(st, off or dt.timezone.utc), K.local(en, off or dt.timezone.utc)
            data.sleeps.append(K.Sleep(LABEL, start=stt, end=enn,
                                       asleep_min=(en - st).total_seconds() / 60 if en else None,
                                       in_bed_min=(en - st).total_seconds() / 60 if en else None))
            continue
        dur = K.num(re.sub(r"s$", "", s.get("duration") or "")) if s.get("duration") else None
        w = K.Workout(LABEL, K.local(st, off or dt.timezone.utc), end=K.local(en, off or dt.timezone.utc) if en else None,
                      type=_pretty(act), duration_s=dur,
                      distance_m=K.num(agg.get("com.google.distance.delta")),
                      calories=K.num(agg.get("com.google.calories.expended")),
                      steps=K.num(agg.get("com.google.step_count.delta")),
                      avg_hr=K.num(agg.get("com.google.heart_rate.summary")))
        sessions.append((st.astimezone(dt.timezone.utc).replace(tzinfo=None) if st.tzinfo else st, w))
        data.workouts.append(w)
    for e in [x for x in entries if TCX_RX.search(x.name)]:
        try:
            t = tracks.read_track(e.name, e.read())
        except Exception as err:  # damaged file: keep going
            data.note(LABEL, f"{e.base}: could not read ({err})")
            continue
        off = tz or _offset(e.base)
        if t.get("start") is None:
            continue
        match = next((w for s0, w in sessions if abs((s0 - t["start"]).total_seconds()) <= 120), None)
        if match is None:
            m = TYPE_RX.search(e.base)
            wtype = t.get("type") if t.get("type") and t.get("type") != "Other" else None
            match = K.Workout(LABEL, K.from_utc(t["start"], off), type=wtype or (m.group(1) if m else "Workout"),
                              duration_s=t.get("duration_s"), distance_m=t.get("distance_m"),
                              calories=t.get("calories"), avg_hr=t.get("avg_hr"), max_hr=t.get("max_hr"),
                              ascent_m=t.get("ascent_m"), file=e.base)
            data.workouts.append(match)
        else:
            match.max_hr = match.max_hr or t.get("max_hr")
            match.avg_hr = match.avg_hr or t.get("avg_hr")
            match.ascent_m = match.ascent_m or t.get("ascent_m")
            match.file = e.base
        if opts["routes"]:
            match.route = t.get("doc")
