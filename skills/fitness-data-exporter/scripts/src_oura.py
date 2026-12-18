"""Oura: Membership hub (membership.ouraring.com) > Data export. The current export is a folder of
semicolon-separated CSVs ('App Data/dailyactivity.csv', dailysleep.csv, dailyreadiness.csv,
sleepmodel.csv, workout.csv, dailyspo2.csv ...) with JSON in some cells. Older exports were one
comma-separated trends CSV (date, Sleep Score, Total Sleep Duration, Steps, ...); both are read.
Sleep times carry their own UTC offset.
"""
import json
import re

import fitkit as K

LABEL = "Oura"
FILES = ("dailyactivity", "dailysleep", "dailyreadiness", "sleepmodel", "workout", "dailyspo2", "dailystress",
         "sleep", "daily_readiness", "daily_activity", "daily_sleep", "oura_sleep", "oura_daily_readiness",
         "oura_daily_activity", "member-portal-dailysleep", "member-portal-dailyreadiness")


def _kind(e):
    b = re.sub(r"\.csv$", "", e.base.lower())
    b = re.sub(r"^(member-portal-|oura_)", "", b)
    return b.replace("_", "")


def detect(bundle, opts):
    out = []
    for e in bundle.entries:
        if not e.name.lower().endswith(".csv"):
            continue
        k = _kind(e)
        head = e.head(600).decode("utf-8", "ignore").splitlines()[0:1]
        h = head[0].lower() if head else ""
        if k in ("dailyactivity", "dailysleep", "dailyreadiness", "sleepmodel", "dailyspo2") and "day" in h:
            out.append(e)
        elif k == "workout" and "activity" in h and "start_datetime" in h:
            out.append(e)
        elif k == "sleep" and "bedtime_start" in h:
            out.append(e)
        elif "oura" in e.base.lower() and "trends" in e.base.lower():
            out.append(e)
        elif re.match(r"date[,;]", h) and "readiness score" in h and "sleep score" in h:
            out.append(e)
    return out


def _js(v):
    if not v or v[:1] not in "{[":
        return {}
    try:
        return json.loads(v)
    except ValueError:
        return {}


def read(bundle, data, opts, entries):
    tz = opts["tz"]
    data.source(LABEL, files=len(entries), kind="Membership hub data export")
    scores = {}
    for e in entries:
        opts["used"].add(e.name)
        k = _kind(e)
        _, rows = e.dicts()
        if k == "dailyactivity":
            for r in rows:
                d = K.parse_date(r.get("day"))
                hi, med = K.num(r.get("high_activity_time")), K.num(r.get("medium_activity_time"))
                data.set_day(LABEL, d, steps=r.get("steps"), calories_total=r.get("total_calories"),
                             calories_active=r.get("active_calories"),
                             active_min=((hi or 0) + (med or 0)) / 60.0 if (hi or med) else None,
                             activity_score=r.get("score"))
        elif k == "dailyreadiness":
            for r in rows:
                data.set_day(LABEL, K.parse_date(r.get("day")),
                             readiness=r.get("score") or r.get("readiness_score"))
        elif k == "dailyspo2":
            for r in rows:
                v = _js(r.get("spo2_percentage")).get("average") if r.get("spo2_percentage", "")[:1] == "{" \
                    else r.get("spo2_percentage")
                data.set_day(LABEL, K.parse_date(r.get("day")), spo2_pct=v)
        elif k == "dailysleep":
            for r in rows:
                d, sc = K.parse_date(r.get("day")), K.num(r.get("score"))
                if d and sc is not None:
                    scores[d] = sc
        elif k in ("sleepmodel", "sleep"):
            for r in rows:
                st, en = K.local(K.parse_dt(r.get("bedtime_start")), tz), K.local(K.parse_dt(r.get("bedtime_end")), tz)
                if not st or not en:
                    continue
                typ = (r.get("type") or "").lower()
                if typ in ("deleted", "rest"):
                    continue
                m = lambda c: (K.num(r.get(c)) or 0) / 60.0 if K.num(r.get(c)) is not None else None
                data.sleeps.append(K.Sleep(
                    LABEL, night=K.parse_date(r.get("day")), start=st, end=en, asleep_min=m("total_sleep_duration"),
                    in_bed_min=m("time_in_bed"), deep_min=m("deep_sleep_duration"), light_min=m("light_sleep_duration"),
                    rem_min=m("rem_sleep_duration"), awake_min=m("awake_time"), efficiency=K.num(r.get("efficiency")),
                    score=K.num(r.get("sleep_score")), avg_hr=K.num(r.get("average_heart_rate")),
                    lowest_hr=K.num(r.get("lowest_heart_rate")), hrv_ms=K.num(r.get("average_hrv")),
                    nap=typ in ("late_nap", "sleep") and typ != "long_sleep" and m("total_sleep_duration") is not None
                    and m("total_sleep_duration") < 180, id=r.get("id")))
                if typ in ("long_sleep", "") and r.get("day"):
                    data.set_day(LABEL, K.parse_date(r.get("day")), resting_hr=r.get("lowest_heart_rate"),
                                 hrv_ms=r.get("average_hrv"), resp_rate=r.get("average_breath"))
        elif k == "workout":
            for r in rows:
                st = K.local(K.parse_dt(r.get("start_datetime")), tz)
                if not st:
                    continue
                data.workouts.append(K.Workout(
                    LABEL, st, end=K.local(K.parse_dt(r.get("end_datetime")), tz),
                    type=re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", r.get("activity") or "workout").capitalize(), name=r.get("label") or None,
                    distance_m=K.num(r.get("distance")) or None, calories=K.num(r.get("calories")), id=r.get("id")))
        else:  # old trends CSV
            for r in rows:
                d = K.parse_date(r.get("date"))
                if not d:
                    continue
                data.set_day(LABEL, d, steps=r.get("Steps"), calories_total=r.get("Total Burn"),
                             calories_active=r.get("Activity Burn"), readiness=r.get("Readiness Score"),
                             activity_score=r.get("Activity Score"), resting_hr=r.get("Average Resting Heart Rate")
                             or r.get("Lowest Resting Heart Rate"), hrv_ms=r.get("Average HRV"),
                             resp_rate=r.get("Respiratory Rate"))
                tot = K.num(r.get("Total Sleep Duration"))
                if tot:
                    st, en = K.parse_dt(r.get("Bedtime Start")), K.parse_dt(r.get("Bedtime End"))
                    sec = lambda c: (K.num(r.get(c)) or 0) / 60.0 if K.num(r.get(c)) is not None else None
                    data.sleeps.append(K.Sleep(LABEL, night=d, start=K.local(st, tz), end=K.local(en, tz),
                                               asleep_min=tot / 60.0, deep_min=sec("Deep Sleep Duration"),
                                               light_min=sec("Light Sleep Duration"), rem_min=sec("REM Sleep Duration"),
                                               awake_min=sec("Awake Time"), score=K.num(r.get("Sleep Score")),
                                               efficiency=K.num(r.get("Sleep Efficiency")),
                                               hrv_ms=K.num(r.get("Average HRV"))))
    for s in data.sleeps:
        if s.source == LABEL and s.score is None and not s.nap:
            s.score = scores.get(s.night)

