"""Samsung Health: Settings > Download personal data. A folder samsunghealth_<name>_<date>/ of CSV files
named com.samsung.<type>.<timestamp>.csv, plus jsons/ with routes and sleep stages.

Every CSV starts with a line naming the data type; the header is on line 2, and columns may carry the
type as a prefix (com.samsung.health.exercise.start_time). Times are UTC with a time_offset column
(UTC+0100). Daily steps: step_daily_trend rows with source_type -2 (all devices combined), else the
highest pedometer_day_summary row of each day (one row per device).
"""
import collections
import datetime as dt
import re

import fitkit as K
import tracks

LABEL = "Samsung Health"
RX = re.compile(r"(^|/)com\.samsung\.(?:shealth|health)\.([a-z0-9_.]+?)\.\d{10,}\.csv$", re.I)
EXERCISE_TYPES = {
    0: "Other workout", 1001: "Walking", 1002: "Running", 2001: "Baseball", 2002: "Softball", 2003: "Cricket", 3001: "Golf",
    3002: "Billiards", 3003: "Bowling", 4001: "Hockey", 4002: "Rugby", 4003: "Basketball", 4004: "Soccer",
    4005: "Handball", 4006: "American football", 5001: "Volleyball", 5002: "Beach volleyball", 6001: "Squash",
    6002: "Tennis", 6003: "Badminton", 6004: "Table tennis", 6005: "Racquetball", 7001: "Boxing",
    7002: "Martial arts", 8001: "Ballet", 8002: "Dancing", 8003: "Ballroom dancing", 9001: "Pilates", 9002: "Yoga",
    10001: "Stretching", 10002: "Jump rope", 10003: "Hula hoop", 10004: "Push-ups", 10005: "Pull-ups",
    10006: "Sit-ups", 10007: "Circuit training", 10008: "Mountain climbers", 10009: "Jumping jacks",
    10010: "Burpees", 10011: "Bench press", 10012: "Squats", 10013: "Lunges", 10014: "Leg press",
    10015: "Leg extensions", 10016: "Leg curls", 10017: "Back extensions", 10018: "Lat pull-downs",
    10019: "Deadlifts", 10020: "Shoulder press", 10021: "Front raises", 10022: "Lateral raises", 10023: "Crunches",
    10024: "Leg raises", 10025: "Plank", 10026: "Arm curls", 10027: "Arm extensions", 11001: "Inline skating",
    11002: "Hang gliding", 11003: "Pistol shooting", 11004: "Archery", 11005: "Horseback riding",
    11007: "Cycling", 11008: "Frisbee", 11009: "Roller skating", 12001: "Aerobics", 13001: "Hiking",
    13002: "Rock climbing", 13003: "Backpacking", 13004: "Mountain biking", 13005: "Orienteering",
    14001: "Swimming", 14002: "Aquarobics", 14003: "Canoeing", 14004: "Sailing", 14005: "Scuba diving",
    14006: "Snorkeling", 14007: "Kayaking", 14008: "Kitesurfing", 14009: "Rafting", 14010: "Rowing",
    14011: "Windsurfing", 14012: "Yachting", 14013: "Water skiing", 15001: "Step machine",
    15002: "Weight machine", 15003: "Exercise bike", 15004: "Rowing machine", 15005: "Treadmill",
    15006: "Elliptical", 16001: "Cross-country skiing", 16002: "Skiing", 16003: "Ice dancing",
    16004: "Ice skating", 16006: "Ice hockey", 16007: "Snowboarding", 16008: "Alpine skiing",
    16009: "Snowshoeing",
}
STAGES = {"40001": "awake", "40002": "light", "40003": "deep", "40004": "rem"}


def detect(bundle, opts):
    return [e for e in bundle.entries if RX.search(e.name)]


def _table(e):
    """Rows as dicts with the 'com.samsung.health.<type>.' prefixes removed."""
    head, rows = e.dicts(skip=1)
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            short = re.sub(r"^com\.samsung\.(?:s?health)\.[a-z0-9_.]+?\.(?=[a-z_0-9]+$)", "", k)
            if short not in d or not d[short]:
                d[short] = v
        out.append(d)
    return out


def _t(r, key, tz):
    t = K.parse_dt(r.get(key))
    if t is None:
        return None
    off = K.get_tz(r.get("time_offset"))
    return K.from_utc(t, tz or off)


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    by = collections.defaultdict(list)
    for e in entries:
        opts["used"].add(e.name)
        by[RX.search(e.name).group(2).lower()].append(e)
    data.source(LABEL, files=len(entries), kind="Download personal data")
    jsons = {e.base.lower(): e for e in bundle.entries if "/jsons/" in e.name.lower()}
    for e in jsons.values():
        opts["used"].add(e.name)

    # ---- daily steps, distance, calories
    trend = [r for e in by.get("step_daily_trend", []) for r in _table(e)]
    combined = [r for r in trend if (r.get("source_type") or "").strip() == "-2"]
    if combined:
        for r in combined:
            d = K.from_ms(r.get("day_time")).date() if K.num(r.get("day_time")) is not None else None
            data.set_day(LABEL, d, steps=r.get("count"), distance_m=r.get("distance"), calories_active=r.get("calorie"))
    else:
        best = {}
        for e in by.get("tracker.pedometer_day_summary", []):
            for r in _table(e):
                t = K.from_ms(r.get("day_time"))
                steps = K.num(r.get("step_count"))
                if t is None or steps is None:
                    continue
                if steps >= (best.get(t.date(), {}).get("steps") or -1):
                    best[t.date()] = {"steps": steps, "distance_m": r.get("distance"),
                                      "calories_active": r.get("calorie"),
                                      "active_min": (K.num(r.get("active_time")) or 0) / 60000.0 or None}
        if len(set(r.get("deviceuuid") for e in by.get("tracker.pedometer_day_summary", []) for r in _table(e))) > 1:
            data.note(LABEL, "Steps were counted by more than one device; each day uses the device with the most "
                             "steps (Samsung Health's combined total was not in the export).")
        for d, v in best.items():
            data.set_day(LABEL, d, **v)
    for e in by.get("tracker.floors_day_summary", []):
        best = {}
        for r in _table(e):
            t, f = K.from_ms(r.get("day_time")), K.num(r.get("floor_count") or r.get("floor"))
            if t and f is not None:
                best[t.date()] = max(best.get(t.date(), 0), f)
        for d, f in best.items():
            data.set_day(LABEL, d, floors=f)

    # ---- exercise
    n_route = 0
    for e in by.get("exercise", []):
        for r in _table(e):
            st = _t(r, "start_time", tz)
            if st is None:
                continue
            code = int(K.num(r.get("exercise_type")) or 0)
            title = (r.get("title") or "").strip()
            wtype = EXERCISE_TYPES.get(code, f"Exercise type {code}")
            w = K.Workout(LABEL, st, end=_t(r, "end_time", tz), type=wtype, name=title or None,
                          duration_s=(K.num(r.get("duration")) or 0) / 1000.0 or None,
                          distance_m=K.num(r.get("distance")) or None,
                          calories=K.num(r.get("calorie")) or K.num(r.get("total_calorie")) or None,
                          avg_hr=K.num(r.get("mean_heart_rate")) or None, max_hr=K.num(r.get("max_heart_rate")) or None,
                          ascent_m=K.num(r.get("altitude_gain")) or None, steps=K.num(r.get("count")) or None,
                          id=r.get("datauuid"))
            loc = (r.get("location_data") or "").strip().lower()
            if opts["routes"] and loc and loc in jsons:
                pts = []
                try:
                    for p in jsons[loc].json():
                        t = K.from_ms(p.get("start_time"))
                        pts.append((K.num(p.get("latitude")), K.num(p.get("longitude")), K.num(p.get("altitude")), t))
                except (K.FitError, AttributeError, TypeError):
                    pts = []
                w.route = tracks.route_from_points(pts)
                n_route += bool(w.route)
            elif loc:
                w.notes.append("route file not in the export")
            data.workouts.append(w)
    if by.get("exercise") and not jsons:
        data.note(LABEL, "No jsons/ folder was in the input, so there are no GPS routes. If the download has a "
                         "jsons/ folder next to the CSV files, include it to get routes as GPX.")

    # ---- sleep (+ stages)
    stages = collections.defaultdict(lambda: collections.Counter())
    for e in by.get("sleep_stage", []):
        for r in _table(e):
            st, en = K.parse_dt(r.get("start_time")), K.parse_dt(r.get("end_time"))
            name = STAGES.get((r.get("stage") or "").strip())
            if st and en and name:
                stages[r.get("sleep_id")][name] += (en - st).total_seconds() / 60.0
    for e in by.get("sleep", []):
        for r in _table(e):
            st, en = _t(r, "start_time", tz), _t(r, "end_time", tz)
            if st is None or en is None:
                continue
            sid = r.get("datauuid")
            sg = stages.get(sid)
            in_bed = (en - st).total_seconds() / 60.0
            asleep = K.num(r.get("sleep_duration"))
            if sg:
                asleep = sg["light"] + sg["deep"] + sg["rem"]
            data.sleeps.append(K.Sleep(
                LABEL, start=st, end=en, in_bed_min=in_bed, asleep_min=asleep if asleep else in_bed,
                deep_min=sg["deep"] if sg else None, light_min=sg["light"] if sg else None,
                rem_min=sg["rem"] if sg else None, awake_min=sg["awake"] if sg else None,
                efficiency=K.num(r.get("efficiency")) or None, score=K.num(r.get("sleep_score")) or None,
                nap=in_bed < 180 and st.hour >= 9 and st.hour < 20, id=sid))

    # ---- weight / body composition
    for e in by.get("weight", []):
        for r in _table(e):
            t, w = _t(r, "start_time", tz), K.num(r.get("weight"))
            if t and w:
                h = K.num(r.get("height"))
                data.body.append(K.Body(LABEL, t, weight_kg=w, body_fat_pct=K.num(r.get("body_fat")) or None,
                                        muscle_kg=K.num(r.get("skeletal_muscle_mass")) or K.num(r.get("muscle_mass")) or None,
                                        bmi=round(w / (h / 100) ** 2, 1) if h else None,
                                        water_pct=None))

    # ---- heart rate: daily resting estimate is not in the export; keep daily HRV and SpO2 when present
    for e in by.get("hrv", []):
        for r in _table(e):
            t = _t(r, "start_time", tz)
            v = K.num(r.get("rmssd") or r.get("hrv"))
            if t and v:
                data.day(LABEL, t.date(), hrv_ms=v)
    for e in by.get("tracker.oxygen_saturation", []):
        for r in _table(e):
            t = _t(r, "start_time", tz)
            v = K.num(r.get("spo2"))
            if t and v:
                data.day(LABEL, t.date(), spo2_pct=v)
    for e in by.get("stress", []):
        for r in _table(e):
            t = _t(r, "start_time", tz)
            v = K.num(r.get("score"))
            if t and v is not None:
                data.day(LABEL, t.date(), stress=v)
