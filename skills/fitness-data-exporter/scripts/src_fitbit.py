"""Fitbit: Google Takeout (Takeout/Fitbit/...) and the older fitbit.com account archive.

Layouts read:
- Global Export Data/ (Takeout) or user-site-export/ or Physical Activity/, Sleep/, Personal & Account/
  (fitbit.com archive): steps-, distance- (cm), calories-, *_active_minutes-, resting_heart_rate-, sleep-,
  exercise-, weight- and fat- JSON files.
- Physical Activity_GoogleData/ (Takeout since 2025): steps_, distance_ (m), calories_, floors_,
  active_minutes_ CSVs, daily_resting_heart_rate.csv, daily_heart_rate_variability.csv,
  daily_oxygen_saturation_*.csv, daily_respiratory_rate.csv, weight.csv (grams).
- Sleep Score/sleep_score.csv, Your Profile/Profile.csv (time zone, height).

Time: minute data and, in Google Takeout, exercise start times are UTC; they are moved to the
profile's time zone (or --tz). Sleep times are local in both kinds; so are exercise times in the
older fitbit.com archive.
Weights in the JSON files follow the account's unit; BMI and height decide kg or lb.
"""
import collections
import datetime as dt
import re

import fitkit as K

LABEL = "Fitbit"
FOLDERS = {"global export data", "user-site-export", "physical activity", "physical activity_googledata", "sleep",
           "sleep score", "personal & account", "your profile", "heart rate variability",
           "health fitness data_googledata", "daily readiness", "oxygen saturation (spo2)", "stress score"}
JSON_RX = re.compile(r"(^|/)(steps|distance|calories|sleep|exercise|weight|fat|resting_heart_rate|very_active_minutes|"
                     r"moderately_active_minutes)-[\d-]+\.json$", re.I)
PA_RX = re.compile(r"/physical activity_googledata/(steps|distance|calories|floors|active_minutes)_\d{4}-\d{2}-\d{2}\.csv$", re.I)


def _root(name):
    parts = name.split("/")
    for i, p in enumerate(parts[:-1]):
        if p.lower() in FOLDERS:
            return "/".join(parts[:i])
    return None


def detect(bundle, opts):
    roots = collections.OrderedDict()
    for e in bundle.entries:
        low = e.name.lower()
        if JSON_RX.search(low) or PA_RX.search(low) or low.endswith("/sleep score/sleep_score.csv"):
            r = _root(e.name)
            if r is not None:
                roots.setdefault(r, []).append(e)
    # a bare 'Sleep/' folder of some other app is not Fitbit: need Fitbit-looking JSON or GoogleData CSVs
    return [r for r, es in roots.items()
            if any(JSON_RX.search(x.name) and _looks_fitbit(x) for x in es) or any(PA_RX.search(x.name.lower()) for x in es)]


def _looks_fitbit(e):
    head = e.head(400).decode("utf-8", "ignore")
    return '"dateTime"' in head or '"logId"' in head


def read(bundle, data, opts, roots):
    for r in roots:
        label = LABEL if len(roots) == 1 else f"{LABEL} ({r.rsplit('/', 1)[-1] or r})"
        _read_root(bundle, data, opts, r, label)


def _read_root(bundle, data, opts, root, label):
    pre = (root + "/") if root else ""
    # root "" (a Fitbit folder passed directly): only that folder's files, not other inputs passed with it
    mine = [e for e in bundle.entries if (e.name.startswith(pre) if root else e.name.split("/", 1)[0].lower() in FOLDERS)]
    for e in mine:
        opts["used"].add(e.name)
    low = {e: e.name[len(pre):].lower() for e in mine}
    takeout = "takeout" in root.lower() or any("_googledata/" in v or v.startswith("global export data/")
                                               for v in low.values())   # 'Global Export Data' is Takeout-only
    profile = next((e for e in mine if low[e].rsplit("/", 1)[-1] == "profile.csv"), None)
    tz, tzname, height_cm = opts["tz"], opts["tz_name"], None
    if profile:
        _, rows = profile.dicts()
        if rows:
            if tz is None and rows[0].get("timezone"):
                tz, tzname = K.get_tz(rows[0]["timezone"]), rows[0]["timezone"]
            height_cm = K.num(rows[0].get("height"))
            if height_cm and rows[0].get("height_unit", "").upper() not in ("", "METRIC") and height_cm < 100:
                height_cm *= 2.54
    data.source(label, files=len(mine), kind="Google Takeout" if takeout else "fitbit.com archive",
                time_zone=tzname or "UTC")
    if tz is None:
        data.note(label, "No time zone in the export (Your Profile/Profile.csv): minute data was added up by UTC "
                         "day. Pass --tz with your time zone (for example --tz Europe/London) "
                         "for local days.")
    utc = lambda t: K.from_utc(t, tz)                          # minute data and Takeout start times
    when = utc if takeout else (lambda t: t)

    files = collections.defaultdict(list)
    for e in mine:
        m = JSON_RX.search(e.name)
        if m:
            files[m.group(2).lower()].append(e)
        m = PA_RX.search("/" + low[e])
        if m:
            files["pa_" + m.group(1).lower()].append(e)
        else:
            base = low[e].rsplit("/", 1)[-1]
            if "_googledata/" in low[e] and base.endswith(".csv"):
                files["pa_" + re.sub(r"(_\d{4}-\d{2}-\d{2})?\.csv$", "", base)].append(e)

    # ---- daily activity: the newer CSVs win over the JSON files for the same metric
    def minute_csv(key, col, field, scale=1.0):
        tot = collections.Counter()
        for e in files.get("pa_" + key, []):
            for r in e.dicts()[1]:
                t, v = K.parse_dt(r.get("timestamp")), K.num(r.get(col))
                if t is not None and v is not None:
                    tot[utc(t).date()] += v * scale
        for d, v in tot.items():
            data.day(label, d, **{field: v})
        return bool(tot)

    def minute_json(key, field, scale=1.0):
        tot = collections.Counter()
        for e in files.get(key, []):
            for r in e.json():
                t, v = K.parse_dt(r.get("dateTime")), K.num(r.get("value"))
                if t is not None and v is not None:
                    tot[utc(t).date()] += v * scale
        for d, v in tot.items():
            data.day(label, d, **{field: v})

    if not minute_csv("steps", "steps", "steps"):
        minute_json("steps", "steps")
    if not minute_csv("distance", "distance", "distance_m"):
        minute_json("distance", "distance_m", 0.01)           # centimeters
    if not minute_csv("calories", "calories", "calories_total"):
        minute_json("calories", "calories_total")
    minute_csv("floors", "floors", "floors")
    if files.get("pa_active_minutes"):
        tot = collections.Counter()
        for e in files["pa_active_minutes"]:
            for r in e.dicts()[1]:
                t = K.parse_dt(r.get("timestamp"))
                v = (K.num(r.get("moderate")) or 0) + (K.num(r.get("very")) or 0)
                if t is not None and v:
                    tot[utc(t).date()] += v
        for d, v in tot.items():
            data.day(label, d, active_min=v)
    else:
        for key in ("very_active_minutes", "moderately_active_minutes"):
            for e in files.get(key, []):
                for r in e.json():
                    data.day(label, K.parse_date(r.get("dateTime")), active_min=r.get("value"))

    def daily_csv(key, col, field):
        n = 0
        for e in files.get("pa_" + key, []):
            for r in e.dicts()[1]:
                d, v = K.parse_date((r.get("timestamp") or "")[:10]), K.num(r.get(col))
                if d and v:                                    # 0.0 means 'not measured' in these files
                    data.day(label, d, **{field: v})
                    n += 1
        return n

    if not daily_csv("daily_resting_heart_rate", "beats per minute", "resting_hr"):
        for e in files.get("resting_heart_rate", []):
            for r in e.json():
                v = r.get("value") or {}
                if isinstance(v, dict) and K.num(v.get("value")):
                    data.day(label, K.parse_date(r.get("dateTime")), resting_hr=v.get("value"))
    daily_csv("daily_heart_rate_variability", "average heart rate variability milliseconds", "hrv_ms")
    daily_csv("daily_oxygen_saturation", "average percentage", "spo2_pct")
    daily_csv("daily_respiratory_rate", "breaths per minute", "resp_rate")
    if not files.get("pa_daily_heart_rate_variability"):
        for e in mine:
            if re.search(r"/daily heart rate variability summary[^/]*\.csv$", "/" + low[e]):
                for r in e.dicts()[1]:
                    data.day(label, K.parse_date((r.get("timestamp") or "")[:10]), hrv_ms=r.get("rmssd"))

    # ---- sleep
    scores = {}
    for e in mine:
        if low[e].endswith("sleep score/sleep_score.csv") or low[e].endswith("/sleep_score.csv"):
            for r in e.dicts()[1]:
                scores[str(r.get("sleep_log_entry_id"))] = K.num(r.get("overall_score"))
    seen = set()
    for e in files.get("sleep", []):
        for s in e.json():
            if not isinstance(s, dict) or s.get("logId") in seen:
                continue
            seen.add(s.get("logId"))
            st, en = K.parse_dt(s.get("startTime")), K.parse_dt(s.get("endTime"))
            summ = (s.get("levels") or {}).get("summary") or {}
            mins = lambda k: (summ.get(k) or {}).get("minutes")
            stages = "deep" in summ
            # sleep start/end are local wall time in both export kinds (checked against UTC minute steps)
            data.sleeps.append(K.Sleep(
                label, night=K.parse_date(s.get("dateOfSleep")) or (en.date() if en else None),
                start=st, end=en, asleep_min=s.get("minutesAsleep"), in_bed_min=s.get("timeInBed"),
                deep_min=mins("deep") if stages else None, light_min=mins("light") if stages else None,
                rem_min=mins("rem") if stages else None,
                awake_min=mins("wake") if stages else s.get("minutesAwake"),
                efficiency=s.get("efficiency"), score=scores.get(str(s.get("logId"))),
                nap=s.get("mainSleep") is False or s.get("isMainSleep") is False, id=s.get("logId")))
    if not seen:
        for e in mine:
            if re.search(r"/usersleeps_[\d-]+\.csv$", "/" + low[e]):
                for r in e.dicts()[1]:
                    st, en = K.parse_dt(r.get("sleep_start")), K.parse_dt(r.get("sleep_end"))
                    off = K.get_tz(r.get("start_utc_offset"))
                    st, en = K.local(st, tz or off), K.local(en, tz or off)
                    data.sleeps.append(K.Sleep(label, start=st, end=en, asleep_min=K.num(r.get("minutes_asleep")),
                                               in_bed_min=K.num(r.get("minutes_in_sleep_period")),
                                               awake_min=K.num(r.get("minutes_awake")), id=r.get("sleep_id")))

    # ---- exercise
    seen = set()
    gps = 0
    for e in files.get("exercise", []):
        for a in e.json():
            if not isinstance(a, dict) or a.get("logId") in seen:
                continue
            seen.add(a.get("logId"))
            st = when(K.parse_dt(a.get("startTime")))
            dist = K.num(a.get("distance"))
            unit = (a.get("distanceUnit") or "Kilometer").lower()
            if dist is not None:
                dist *= K.M_PER_MI if unit.startswith("mile") else 1000.0
            w = K.Workout(label, st, type=a.get("activityName") or "Workout", duration_s=_ms(a.get("duration")),
                          moving_s=_ms(a.get("activeDuration")), distance_m=dist, calories=K.num(a.get("calories")),
                          avg_hr=K.num(a.get("averageHeartRate")), steps=K.num(a.get("steps")), id=a.get("logId"))
            if a.get("hasGps") or a.get("tcxLink"):
                gps += 1
                w.notes.append("GPS route not included in the export")
            data.workouts.append(w)
    if gps:
        data.note(label, f"{gps} workout(s) were recorded with GPS, but Fitbit's export does not include the routes. "
                         "Download each one as TCX from the Fitbit website (Exercise > the workout > Export as TCX) "
                         "and run this again with the TCX files to get GPX files.")

    # ---- weight and body fat
    if files.get("pa_weight"):
        for e in files["pa_weight"]:
            for r in e.dicts()[1]:
                t, g = K.parse_dt(r.get("timestamp")), K.num(r.get("weight grams"))
                if t and g:
                    data.body.append(K.Body(label, utc(t), weight_kg=g / 1000.0))
    else:
        guessed = False
        for e in files.get("weight", []):
            for r in e.json():
                t = K.parse_dt(f"{r.get('date')} {r.get('time') or '00:00:00'}")
                w, bmi = K.num(r.get("weight")), K.num(r.get("bmi"))
                if not t or not w:
                    continue
                kg, how = _weight_kg(w, bmi, height_cm)
                guessed |= how == "guess"
                data.body.append(K.Body(label, t, weight_kg=kg, bmi=bmi, body_fat_pct=K.num(r.get("fat"))))
        if guessed:
            data.note(label, "Weight unit was not certain (no BMI or height): values over 120 were read as pounds.")
    fat = {}
    for e in files.get("fat", []):
        for r in e.json():
            fat[K.parse_date(r.get("date"))] = K.num(r.get("fat"))
    if fat:
        for b in data.body:
            if b.source == label and b.body_fat_pct is None:
                b.body_fat_pct = fat.get(b.time.date())


def _ms(v):
    v = K.num(v)
    return v / 1000.0 if v is not None else None


def _weight_kg(w, bmi, height_cm):
    if bmi and height_cm:
        est = bmi * (height_cm / 100.0) ** 2
        return (w * K.KG_PER_LB, "lb") if abs(w * K.KG_PER_LB - est) < abs(w - est) else (w, "kg")
    return (w * K.KG_PER_LB, "guess") if w > 120 else (w, "guess")
