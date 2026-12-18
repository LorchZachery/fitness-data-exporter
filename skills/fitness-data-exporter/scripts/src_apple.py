"""Apple Health: iPhone Health app > your picture > Export All Health Data. export.zip holds
apple_health_export/export.xml (the name can be localized, e.g. Exportieren.xml) and
workout-routes/route_*.gpx. export.xml is read as a stream, so multi-gigabyte files work.

When an iPhone and an Apple Watch both count the same steps, Health stores both. Each day here uses the
source (device or app) with the highest total for that metric instead of adding them, close to what the
Health app shows. Dates keep the time zone stored with each record.
"""
import collections
import datetime as dt
import re
import xml.etree.ElementTree as ET

import fitkit as K
import tracks

LABEL = "Apple Health"
P = "HKQuantityTypeIdentifier"
SUM = {P + "StepCount": "steps", P + "DistanceWalkingRunning": "distance_m", P + "FlightsClimbed": "floors",
       P + "ActiveEnergyBurned": "calories_active", P + "AppleExerciseTime": "active_min",
       P + "BasalEnergyBurned": "_basal"}
AVG = {P + "RestingHeartRate": "resting_hr", P + "HeartRateVariabilitySDNN": "hrv_ms",
       P + "OxygenSaturation": "spo2_pct", P + "RespiratoryRate": "resp_rate"}
BODY = {P + "BodyMass": "weight_kg", P + "BodyFatPercentage": "body_fat_pct", P + "BodyMassIndex": "bmi",
        P + "LeanBodyMass": "_lean"}
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
TO_M = {"m": 1.0, "km": 1000.0, "mi": K.M_PER_MI, "ft": 0.3048, "yd": 0.9144, "cm": 0.01}
TO_KG = {"kg": 1.0, "lb": K.KG_PER_LB, "g": 0.001, "st": 6.35029318}
TO_KCAL = {"kcal": 1.0, "Cal": 1.0, "kJ": 1 / 4.184, "cal": 0.001}
NICE = {"TraditionalStrengthTraining": "Strength training", "FunctionalStrengthTraining": "Functional strength",
        "HighIntensityIntervalTraining": "HIIT", "MixedCardio": "Mixed cardio", "Other": "Workout",
        "CoreTraining": "Core training", "CrossTraining": "Cross training"}


def detect(bundle, opts):
    out = []
    for e in bundle.entries:
        if e.name.lower().endswith(".xml") and not e.name.lower().endswith("export_cda.xml"):
            head = e.head(4096).decode("utf-8", "replace")
            if "<!DOCTYPE HealthData" in head or "<HealthData" in head:
                out.append(e)
    return out


def _pretty(t):
    t = re.sub(r"^HKWorkoutActivityType", "", t or "")
    return NICE.get(t) or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).capitalize() or "Workout"


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    routes = {}
    for e in bundle.entries:
        if re.search(r"(^|/)workout-routes/[^/]+\.gpx$", e.name, re.I):
            routes[e.base.lower()] = e
            opts["used"].add(e.name)
    daily = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(float)))
    avgs = collections.defaultdict(list)
    sleep = collections.defaultdict(list)
    body = {}
    n_files = 0
    for e in entries:
        opts["used"].add(e.name)
        n_files += 1
        try:
            with e.open() as fh:
                _parse(fh, tz, daily, avgs, sleep, body, routes, data, opts)
        except ET.ParseError as err:
            data.note(LABEL, f"{e.base} is damaged or cut off ({err}); read everything before that point. Export "
                             "again from the Health app if numbers look short.")
    _match_loose_routes(routes, data, opts)
    data.source(LABEL, files=n_files + len(routes), kind="Export All Health Data")
    multi = set()
    for field, days in daily.items():
        for d, srcs in days.items():
            if field == "_basal":
                continue
            if len(srcs) > 1:
                multi.add(field)
            data.set_day(LABEL, d, **{field: max(srcs.values())})
            if field == "calories_active" and "_basal" in daily and d in daily["_basal"]:
                data.set_day(LABEL, d, calories_total=max(srcs.values()) + max(daily["_basal"][d].values()))
    if multi & {"steps", "distance_m"}:
        data.note(LABEL, "Steps and distance were recorded by more than one device (for example iPhone and Apple "
                         "Watch). Each day uses the device with the highest total instead of adding them.")
    for (d, field), vals in avgs.items():
        data.set_day(LABEL, d, **{field: sum(vals) / len(vals)})
    for (t, _), b in sorted(body.items()):
        data.body.append(K.Body(LABEL, t, **{k: v for k, v in b.items() if not k.startswith("_")}))
    _sleep(sleep, data)


def _match_loose_routes(routes, data, opts):
    """Route files that export.xml doesn't link (older exports, or a trimmed export.xml): match them to
    a workout by start time, within 2 minutes."""
    linked = routes.pop("_linked", set())
    mine = [(w, u) for w, u in routes.pop("_unlinked", []) if w.route is None]
    loose = [k for k in routes if k not in linked]
    if not loose or not opts["routes"]:
        return
    unused = 0
    for k in loose:
        try:
            t = tracks.read_track(routes[k].name, routes[k].read())
        except Exception:
            t = {}
        best = None
        if t.get("start") and t.get("doc") is not None:
            best = min(mine, key=lambda x: abs((x[1] - t["start"]).total_seconds()), default=None)
            if best is not None and abs((best[1] - t["start"]).total_seconds()) > 120:
                best = None
        if best is None:
            unused += 1
            continue
        best[0].route, best[0].file = t["doc"], routes[k].base
        mine.remove(best)
    if unused:
        data.note(LABEL, f"{unused} route file(s) in workout-routes/ matched no workout in export.xml; "
                         "they were not used.")


def _when(s, tz):
    return K.local(K.parse_dt(s), tz)


def _parse(fh, tz, daily, avgs, sleep, body, routes, data, opts):
    it = ET.iterparse(fh, events=("start", "end"))
    root = None
    cur_workout = None
    n = 0
    for kind, el in it:
        if root is None:
            root = el
            continue
        tag = el.tag
        if kind == "start":
            if tag == "Workout":
                cur_workout = {"stats": {}, "route": None, "points": []}
            continue
        if tag == "Record":
            a = el.attrib
            typ = a.get("type")
            if typ in SUM or typ in AVG or typ in BODY:
                t = _when(a.get("startDate"), tz)
                v = K.num(a.get("value"))
                if t is None or v is None:
                    pass
                elif typ in SUM:
                    f = SUM[typ]
                    unit = a.get("unit", "")
                    if f == "distance_m":
                        v *= TO_M.get(unit, 1000.0)
                    elif f in ("calories_active", "_basal"):
                        v *= TO_KCAL.get(unit, 1.0)
                    daily[f][t.date()][a.get("sourceName") or "?"] += v
                elif typ in AVG:
                    f = AVG[typ]
                    if f == "spo2_pct" and v <= 1.0:
                        v *= 100
                    avgs[(t.date(), f)].append(v)
                else:
                    f = BODY[typ]
                    unit = a.get("unit", "")
                    if f == "weight_kg":
                        v *= TO_KG.get(unit, 1.0)
                    elif f == "body_fat_pct" and v <= 1.0:
                        v *= 100
                    key = (t.replace(second=0, microsecond=0), 0)
                    body.setdefault(key, {})[f] = v
            elif typ == SLEEP:
                a = el.attrib
                t0, t1 = _when(a.get("startDate"), tz), _when(a.get("endDate"), tz)
                if t0 and t1 and t1 > t0:
                    sleep[a.get("sourceName") or "?"].append((t0, t1, a.get("value") or ""))
            el.clear()
            n += 1
            if n % 20000 == 0:
                root.clear()          # keep memory flat on multi-gigabyte exports
        elif tag == "WorkoutStatistics" and cur_workout is not None:
            a = el.attrib
            cur_workout["stats"][a.get("type", "")] = a
        elif tag == "FileReference" and cur_workout is not None:
            cur_workout["route"] = (el.get("path") or "").rsplit("/", 1)[-1].lower()
        elif tag == "Location" and cur_workout is not None and opts["routes"]:
            a = el.attrib
            t = K.parse_dt(a.get("date"))
            if t is not None and t.tzinfo:
                t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
            cur_workout["points"].append((K.num(a.get("latitude")), K.num(a.get("longitude")),
                                          K.num(a.get("altitude")), t))
        elif tag == "Workout":
            _workout(el, cur_workout or {"stats": {}}, tz, routes, data, opts)
            cur_workout = None
            el.clear()
            root.clear()
        elif tag in ("ActivitySummary", "Correlation", "ClinicalRecord", "Audiogram", "VisionPrescription"):
            el.clear()


def _workout(el, w, tz, routes, data, opts):
    a = el.attrib
    st, en = _when(a.get("startDate"), tz), _when(a.get("endDate"), tz)
    if st is None:
        return
    dur = K.num(a.get("duration"))
    unit = a.get("durationUnit", "min")
    dur = dur * {"min": 60, "s": 1, "hr": 3600, "h": 3600}.get(unit, 60) if dur is not None else None
    dist = K.num(a.get("totalDistance"))
    if dist is not None:
        dist *= TO_M.get(a.get("totalDistanceUnit", "km"), 1000.0)
    cal = K.num(a.get("totalEnergyBurned"))
    if cal is not None:
        cal *= TO_KCAL.get(a.get("totalEnergyBurnedUnit", "kcal"), 1.0)
    avg_hr = max_hr = None
    for typ, s in w["stats"].items():
        if typ.endswith("HeartRate"):
            avg_hr, max_hr = K.num(s.get("average")), K.num(s.get("maximum"))
        elif typ.startswith(P + "Distance") and dist is None:
            dist = (K.num(s.get("sum")) or 0) * TO_M.get(s.get("unit", "km"), 1000.0) or None
        elif typ == P + "ActiveEnergyBurned" and cal is None:
            cal = (K.num(s.get("sum")) or 0) * TO_KCAL.get(s.get("unit", "kcal"), 1.0) or None
    out = K.Workout(LABEL, st, end=en, type=_pretty(a.get("workoutActivityType")), duration_s=dur, distance_m=dist,
                    calories=cal, avg_hr=avg_hr, max_hr=max_hr)
    t0 = K.parse_dt(a.get("startDate"))
    if w.get("route"):
        routes.setdefault("_linked", set()).add(w["route"])
    elif t0 is not None and t0.tzinfo:
        routes.setdefault("_unlinked", []).append((out, t0.astimezone(dt.timezone.utc).replace(tzinfo=None)))
    if opts["routes"]:
        if w.get("route") and w["route"] in routes:
            try:
                t = tracks.read_track(routes[w["route"]].name, routes[w["route"]].read())
                out.route, out.file = t.get("doc"), routes[w["route"]].base
            except Exception as err:
                out.notes.append(f"route file unreadable ({err})")
        elif w.get("points"):
            out.route = tracks.route_from_points(w["points"])
        elif w.get("route"):
            out.notes.append("route file not in the input")
    data.workouts.append(out)


def _sleep(sleep, data):
    nights = {}
    for src, iv in sleep.items():
        iv.sort()
        sessions, cur = [], []
        for x in iv:
            if cur and (x[0] - max(c[1] for c in cur)).total_seconds() > 3 * 3600:
                sessions.append(cur)
                cur = []
            cur.append(x)
        if cur:
            sessions.append(cur)
        for s in sessions:
            mins = collections.Counter()
            for t0, t1, v in s:
                stage = v.replace("HKCategoryValueSleepAnalysis", "")
                mins[stage] += (t1 - t0).total_seconds() / 60.0
            asleep = sum(m for k, m in mins.items() if k.startswith("Asleep"))
            start, end = min(x[0] for x in s), max(x[1] for x in s)
            rec = K.Sleep(LABEL, start=start, end=end, asleep_min=asleep or None,
                          in_bed_min=(end - start).total_seconds() / 60.0,
                          deep_min=mins.get("AsleepDeep"), light_min=mins.get("AsleepCore"),
                          rem_min=mins.get("AsleepREM"), awake_min=mins.get("Awake"),
                          nap=(end - start).total_seconds() < 3 * 3600 and 9 <= start.hour < 20)
            if not asleep:
                rec.asleep_min = None
            key = (rec.night, rec.nap, start.hour // 6 if rec.nap else 0)
            best = nights.get(key)
            if best is None or (rec.asleep_min or 0) > (best.asleep_min or 0):
                nights[key] = rec
    data.sleeps.extend(nights.values())
