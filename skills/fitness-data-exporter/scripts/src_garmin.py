"""Garmin Connect: the account data export (Garmin account > Data Management > Export your data). A zip
with DI_CONNECT/:
- DI-Connect-Fitness/<user>_<n>_summarizedActivities.json: every activity. Units: distance and elevation
  in centimeters, durations in milliseconds, calories in kilojoules (divided by 4.184 here),
  startTimeLocal is local wall time in epoch milliseconds.
- DI-Connect-Aggregator/UDSFile_<from>_<to>.json: one row per day (steps, distance, calories, resting
  heart rate, intensity minutes, stress, body battery).
- DI-Connect-Wellness/<user>_sleepData.json: nights (GMT times, stage seconds, sleep score).
- DI-Connect-Uploaded-Files/UploadedFiles_*.zip: the original FIT files (GPS routes).
- DI-Connect-Wellness/*userBioMetrics*.json or DI-Connect-User weight files: weight in grams.
"""
import collections
import datetime as dt
import re

import fitkit as K
import tracks

LABEL = "Garmin"
KJ_PER_KCAL = 4.184
TYPES = {"indoor_cycling": "Indoor cycling", "treadmill_running": "Treadmill running", "strength_training": "Strength training",
         "lap_swimming": "Pool swim", "open_water_swimming": "Open water swim", "trail_running": "Trail running",
         "road_biking": "Road cycling", "mountain_biking": "Mountain biking", "indoor_rowing": "Indoor rowing",
         "rowing_v2": "Rowing", "indoor_cardio": "Indoor cardio", "resort_skiing_snowboarding_ws": "Skiing / snowboarding",
         "backcountry_skiing_snowboarding_ws": "Backcountry skiing", "e_bike_fitness": "E-bike"}



def _nice_type(key):
    """'cross_country_skiing_ws' -> 'Cross country skiing'; 'biketoruntransition_v2' -> 'Bike to run transition'."""
    key = re.sub(r"_(v\d+|ws)$", "", key.lower())
    key = TYPES.get(key) or {"biketoruntransition": "Bike to run transition",
                             "swimtobiketransition": "Swim to bike transition"}.get(key) or key
    return key.replace("_", " ").capitalize() if "_" in key or key.islower() else key


def detect(bundle, opts):
    return [e for e in bundle.entries if re.search(r"(^|/)di[_-]connect", e.name, re.I) or re.search(
        r"(summarizedactivities\d*\.json|(^|/)udsfile_[\d_-]+\.json|_sleepdata\.json)$", e.name, re.I)]


ACTS_RX = re.compile(r"summarizedactivities\d*\.json$", re.I)


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    for e in entries:
        opts["used"].add(e.name)
    low = lambda e: e.name.lower()
    data.source(LABEL, files=len(entries), kind="Garmin Connect data export")

    # ---- daily summaries, and each day's UTC offset (for sleep times)
    offsets = {}
    best = {}                     # day -> steps of the row kept (overlapping files can hold a partial copy)
    for e in entries:
        if not re.search(r"(^|/)udsfile_[^/]*\.json$", low(e)):
            continue
        for r in e.json() or []:
            if not isinstance(r, dict):
                continue
            d = K.parse_date(r.get("calendarDate"))
            steps = K.num(r.get("totalSteps")) or 0
            if not d or (d in best and steps <= best[d]):
                continue
            best[d] = steps
            gmt, loc = K.parse_dt(r.get("wellnessStartTimeGmt")), K.parse_dt(r.get("wellnessStartTimeLocal"))
            if gmt and loc:
                offsets[d] = loc - gmt
            stress = None
            for a in ((r.get("allDayStress") or {}).get("aggregatorList") or []):
                if a.get("type") == "TOTAL" and (a.get("averageStressLevel") or -1) >= 0:
                    stress = a.get("averageStressLevel")
            bb = None
            for s in ((r.get("bodyBattery") or {}).get("bodyBatteryStatList") or []):
                if s.get("bodyBatteryStatType") == "HIGHEST":
                    bb = s.get("statsValue")
            floors = K.num(r.get("floorsAscended"))
            if floors is None and K.num(r.get("floorsAscendedInMeters")) is not None:
                floors = K.num(r.get("floorsAscendedInMeters")) / 3.048
            data.set_day(LABEL, d, steps=r.get("totalSteps"), distance_m=K.num(r.get("wellnessDistanceMeters"))
                         if K.num(r.get("wellnessDistanceMeters")) is not None else r.get("totalDistanceMeters"),
                         calories_total=r.get("totalKilocalories"), calories_active=r.get("activeKilocalories"),
                         resting_hr=r.get("restingHeartRate") or None, floors=floors,
                         active_min=(K.num(r.get("moderateIntensityMinutes")) or 0)
                         + (K.num(r.get("vigorousIntensityMinutes")) or 0) or None,
                         stress=stress, body_battery_max=bb,
                         resp_rate=(r.get("respiration") or {}).get("avgWakingRespirationValue"))

    # ---- original FIT files, matched to activities by start time
    fits = []
    if opts["routes"]:
        for e in entries:
            if tracks.is_track(e.name) and "uploaded-files" in low(e):
                try:
                    t = tracks.read_track(e.name, e.read())
                except Exception as err:
                    data.note(LABEL, f"{e.base}: could not read ({err})")
                    continue
                if t.get("start"):
                    fits.append((t, e))

    # ---- activities
    seen = set()
    n = 0
    for e in entries:
        if not ACTS_RX.search(low(e)):
            continue
        raw = e.json()
        acts = []
        for block in raw if isinstance(raw, list) else [raw]:
            if isinstance(block, dict) and "summarizedActivitiesExport" in block:
                acts.extend(block["summarizedActivitiesExport"])
            elif isinstance(block, dict) and "activityId" in block:
                acts.append(block)
        for a in acts:
            if a.get("activityId") in seen:
                continue
            seen.add(a.get("activityId"))
            gmt = K.from_ms(a.get("startTimeGmt") or a.get("beginTimestamp"))
            st = K.from_utc(gmt, tz) if tz and gmt else K.from_ms(a.get("startTimeLocal")) or gmt
            if st is None:
                continue
            at = a.get("activityType") or "workout"
            if isinstance(at, dict):
                at = at.get("typeKey") or "workout"
            cal = K.num(a.get("calories"))
            w = K.Workout(LABEL, st, type=TYPES.get(at) or _nice_type(at), name=a.get("name"),
                          duration_s=(K.num(a.get("elapsedDuration")) or K.num(a.get("duration")) or 0) / 1000.0 or None,
                          moving_s=(K.num(a.get("movingDuration")) or 0) / 1000.0 or None,
                          distance_m=(K.num(a.get("distance")) or 0) / 100.0 or None,
                          calories=cal / KJ_PER_KCAL if cal else None,
                          avg_hr=a.get("avgHr"), max_hr=a.get("maxHr"), steps=a.get("steps"),
                          ascent_m=(K.num(a.get("elevationGain")) or 0) / 100.0 or None, id=a.get("activityId"))
            if gmt and fits:
                for i, (t, fe) in enumerate(fits):
                    if abs((t["start"] - gmt).total_seconds()) <= 120:
                        w.route, w.file = t.get("doc"), fe.base
                        fits.pop(i)
                        break
            n += 1
            data.workouts.append(w)
    for t, fe in fits:                       # FIT files with no activity in the summary list
        if t.get("doc") is None and not t.get("type"):
            continue
        off = offsets.get(t["start"].date())
        st = K.from_utc(t["start"], tz) if tz else (t["start"] + off if off else t["start"])
        data.workouts.append(K.Workout(LABEL, st, type=t.get("type") or "Workout", duration_s=t.get("duration_s"),
                                       distance_m=t.get("distance_m"), calories=t.get("calories"),
                                       avg_hr=t.get("avg_hr"), max_hr=t.get("max_hr"), ascent_m=t.get("ascent_m"),
                                       route=t.get("doc"), file=fe.base))
    if n and opts["routes"] and not any("uploaded-files" in low(e) for e in entries):
        data.note(LABEL, "No original FIT files (DI-Connect-Uploaded-Files) in the input, so no GPS routes. They are "
                         "in the full export zip.")

    # ---- sleep
    for e in entries:
        if not low(e).endswith("_sleepdata.json"):
            continue
        for s in e.json() or []:
            if not isinstance(s, dict):
                continue
            g0, g1 = K.parse_dt(s.get("sleepStartTimestampGMT")), K.parse_dt(s.get("sleepEndTimestampGMT"))
            if not g0 or not g1:
                continue
            night = K.parse_date(s.get("calendarDate"))
            off = offsets.get(night) if night else None
            conv = (lambda t: K.from_utc(t, tz)) if tz else ((lambda t: t + off) if off is not None else (lambda t: t))
            secs = lambda k: (K.num(s.get(k)) or 0) / 60.0
            asleep = secs("deepSleepSeconds") + secs("lightSleepSeconds") + secs("remSleepSeconds")
            data.sleeps.append(K.Sleep(
                LABEL, night=night, start=conv(g0), end=conv(g1), asleep_min=asleep or None,
                in_bed_min=(g1 - g0).total_seconds() / 60.0, deep_min=secs("deepSleepSeconds"),
                light_min=secs("lightSleepSeconds"), rem_min=secs("remSleepSeconds"),
                awake_min=secs("awakeSleepSeconds"), score=_score(s)))
        if offsets == {} and not tz:
            data.note(LABEL, "Sleep times are GMT (no daily summaries to find your time zone). Pass --tz.")

    # ---- weight
    for e in entries:
        if not re.search(r"(biometrics|weight)[^/]*\.json$", low(e)):
            continue
        rows = e.json()
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict):
                continue
            g = K.num(r.get("weight"))
            meta = r.get("metaData") or {}
            t = K.from_ms(r.get("timestampGMT") or r.get("samplePk") or meta.get("sampleTimestamp")) \
                or K.parse_dt(r.get("calendarDate") or meta.get("calendarDate"))
            if g and t:
                data.body.append(K.Body(LABEL, t, weight_kg=g / 1000.0 if g > 1000 else g,
                                        bmi=K.num(r.get("bmi")), body_fat_pct=K.num(r.get("bodyFat")),
                                        muscle_kg=(K.num(r.get("muscleMass")) or 0) / 1000.0 or None,
                                        water_pct=K.num(r.get("bodyWater"))))


def _score(s):
    sc = (s.get("sleepScores") or {}).get("overallScore")
    if isinstance(sc, dict):
        return sc.get("value")
    return sc
