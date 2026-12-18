"""Tables, summaries and the markdown report built from fitkit.Data (shared by info, summary, export)."""
import collections
import datetime as dt

import fitkit as K

PACE_TYPES = ("run", "walk", "hik", "treadmill", "jog")


def main_sleep_by_night(data):
    """(source, night) -> the longest non-nap sleep."""
    out = {}
    for s in data.sleeps:
        if s.nap or s.night is None:
            continue
        k = (s.source, s.night)
        if k not in out or (s.asleep_min or 0) > (out[k].asleep_min or 0):
            out[k] = s
    return out


def _keep(headers, rows, always=2):
    """Drop columns that are empty in every row (keeps the first `always` columns)."""
    keep = [i for i, _ in enumerate(headers) if i < always or any(r[i] not in (None, "") for r in rows)]
    return [headers[i] for i in keep], [[r[i] for i in keep] for r in rows]


def daily_table(data, u):
    sleep = main_sleep_by_night(data)
    headers = ["Date", "Source", "Steps", f"Distance ({u.dist})", "Floors", "Active minutes", "Calories burned",
               "Active calories", "Resting heart rate", "HRV (ms)", "SpO2 %", "Breathing rate", "Stress",
               "Readiness / recovery", "Activity score", "Strain", "Body battery high", "Sleep (hours)", "Sleep score"]
    rows = []
    keys = set(data.days) | {k for k in sleep}
    for src, d in sorted(keys, key=lambda k: (k[1], k[0])):
        v = data.days.get((src, d), {})
        s = sleep.get((src, d))
        rows.append([d, src, K.r1(v.get("steps"), 0), u.d(v.get("distance_m")), K.r1(v.get("floors"), 0),
                     K.r1(v.get("active_min"), 0), K.r1(v.get("calories_total"), 0), K.r1(v.get("calories_active"), 0),
                     K.r1(v.get("resting_hr")), K.r1(v.get("hrv_ms")), K.r1(v.get("spo2_pct")),
                     K.r1(v.get("resp_rate")), K.r1(v.get("stress")), K.r1(v.get("readiness"), 0),
                     K.r1(v.get("activity_score"), 0), K.r1(v.get("strain")), K.r1(v.get("body_battery_max"), 0),
                     K.r1(s.asleep_min / 60.0, 2) if s and s.asleep_min else None, K.r1(s.score, 0) if s else None])
    return _keep(headers, rows)


def pace(w, u):
    if not w.distance_m or not (w.moving_s or w.duration_s) or not any(x in (w.type or "").lower() for x in PACE_TYPES):
        return None
    secs = (w.moving_s or w.duration_s) / (w.distance_m / (K.M_PER_MI if u.imperial else 1000.0))
    if secs <= 0 or secs > 3600:
        return None
    return f"{int(secs // 60)}:{int(secs % 60):02d}"


def workouts_table(data, u, route_files=None):
    headers = ["Start", "End", "Source", "Type", "Name", "Duration", "Duration (min)", "Moving (min)",
               f"Distance ({u.dist})", f"Pace (min/{u.dist})", f"Avg speed ({u.dist}/h)", "Calories", "Avg heart rate",
               "Max heart rate", "Steps", f"Climb ({'ft' if u.imperial else 'm'})", "Route file", "Notes"]
    rows = []
    for i, w in enumerate(data.workouts):
        spd = None
        if w.distance_m and (w.moving_s or w.duration_s):
            spd = round(u.d(w.distance_m, 4) / ((w.moving_s or w.duration_s) / 3600.0), 1)
        rows.append([w.start, w.end, w.source, w.type, w.name if w.name != w.type else None, K.fmt_dur(w.duration_s),
                     K.r1(w.duration_s / 60.0) if w.duration_s else None, K.r1(w.moving_s / 60.0) if w.moving_s else None,
                     u.d(w.distance_m) if w.distance_m else None, pace(w, u), spd, K.r1(w.calories, 0),
                     K.r1(w.avg_hr, 0), K.r1(w.max_hr, 0), K.r1(w.steps, 0),
                     K.r1(u.h(w.ascent_m), 0) if w.ascent_m else None,
                     (route_files or {}).get(i), "; ".join(w.notes) or None])
    return _keep(headers, rows, always=4)


def sleep_table(data):
    headers = ["Night", "Source", "Start", "End", "Asleep (hours)", "In bed (hours)", "Deep (min)", "Light (min)",
               "REM (min)", "Awake (min)", "Efficiency %", "Score", "Avg heart rate", "Lowest heart rate", "HRV (ms)", "Nap"]
    rows = []
    for s in data.sleeps:
        rows.append([s.night, s.source, s.start, s.end, K.r1(s.asleep_min / 60.0, 2) if s.asleep_min else None,
                     K.r1(s.in_bed_min / 60.0, 2) if s.in_bed_min else None, K.r1(s.deep_min, 0), K.r1(s.light_min, 0),
                     K.r1(s.rem_min, 0), K.r1(s.awake_min, 0), K.r1(s.efficiency, 0), K.r1(s.score, 0),
                     K.r1(s.avg_hr, 0), K.r1(s.lowest_hr, 0), K.r1(s.hrv_ms, 0), "yes" if s.nap else None])
    return _keep(headers, rows)


def body_table(data, u):
    headers = ["Date and time", "Source", f"Weight ({u.weight})", "BMI", "Body fat %", f"Muscle ({u.weight})", "Water %"]
    rows = [[b.time, b.source, u.w(b.weight_kg), K.r1(b.bmi), K.r1(b.body_fat_pct), u.w(b.muscle_kg), K.r1(b.water_pct)]
            for b in data.body]
    return _keep(headers, rows)


# ------------------------------------------------------------------ summaries

def _avg(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def period_key(d, by):
    if by == "year":
        return str(d.year)
    if by == "month":
        return f"{d.year}-{d.month:02d}"
    if by == "week":
        iso = d.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    return d.isoformat()


def summarize(data, u, by="year"):
    """Rows per (period, source) with totals and averages."""
    sleep = main_sleep_by_night(data)
    agg = collections.OrderedDict()

    def slot(p, src):
        return agg.setdefault((p, src), {"days": 0, "steps": [], "dist": [], "active": [], "rhr": [], "hrv": [],
                                         "sleep": [], "score": [], "workouts": 0, "w_secs": 0.0, "w_dist": 0.0,
                                         "weights": []})
    for (src, d), v in data.days.items():
        a = slot(period_key(d, by), src)
        if v.get("steps") or v.get("distance_m") or v.get("calories_total"):
            a["days"] += 1
        a["steps"].append(v.get("steps"))
        a["dist"].append(v.get("distance_m"))
        a["active"].append(v.get("active_min"))
        a["rhr"].append(v.get("resting_hr"))
        a["hrv"].append(v.get("hrv_ms"))
    for (src, n), s in sleep.items():
        a = slot(period_key(n, by), src)
        a["sleep"].append(s.asleep_min)
        a["score"].append(s.score)
    for w in data.workouts:
        a = slot(period_key(w.start.date(), by), w.source)
        a["workouts"] += 1
        a["w_secs"] += w.duration_s or 0
        a["w_dist"] += w.distance_m or 0
    for b in data.body:
        if b.weight_kg:
            slot(period_key(b.time.date(), by), b.source)["weights"].append(b.weight_kg)
    rows = []
    for (p, src), a in sorted(agg.items()):
        steps = [x for x in a["steps"] if x]
        rows.append({
            "period": p, "source": src, "days_with_data": a["days"],
            "steps_total": round(sum(steps)) if steps else None,
            "steps_per_day": round(sum(steps) / len(steps)) if steps else None,
            "distance": u.d(sum(x for x in a["dist"] if x), 1) if any(a["dist"]) else None,
            "active_min_per_day": K.r1(_avg([x for x in a["active"] if x]), 0),
            "resting_hr": K.r1(_avg(a["rhr"])), "hrv_ms": K.r1(_avg(a["hrv"])),
            "sleep_hours": K.r1(_avg(a["sleep"]) / 60.0, 2) if _avg(a["sleep"]) else None,
            "sleep_score": K.r1(_avg(a["score"]), 0),
            "workouts": a["workouts"] or None, "workout_hours": K.r1(a["w_secs"] / 3600.0) if a["w_secs"] else None,
            "workout_distance": u.d(a["w_dist"], 1) if a["w_dist"] else None,
            "weight_start": u.w(a["weights"][0]) if a["weights"] else None,
            "weight_end": u.w(a["weights"][-1]) if a["weights"] else None,
        })
    return rows


SUMMARY_COLS = [("period", "Period"), ("source", "Source"), ("days_with_data", "Days"), ("steps_per_day", "Steps/day (days with steps)"),
                ("steps_total", "Steps"), ("distance", "Distance ({d})"), ("active_min_per_day", "Active min/day"),
                ("resting_hr", "Resting HR"), ("hrv_ms", "HRV"), ("sleep_hours", "Sleep h/night"),
                ("sleep_score", "Sleep score"), ("workouts", "Workouts"), ("workout_hours", "Workout hours"),
                ("workout_distance", "Workout distance ({d})"), ("weight_start", "Weight first ({w})"),
                ("weight_end", "Weight last ({w})")]


def summary_md(rows, u):
    cols = [(k, h.format(d=u.dist, w=u.weight)) for k, h in SUMMARY_COLS if any(r.get(k) not in (None, "") for r in rows)
            or k in ("period", "source")]
    def f(v):
        if isinstance(v, float):
            return f"{v:,.1f}" if v != int(v) else f"{v:,.0f}"
        if isinstance(v, int):
            return f"{v:,}"
        return v
    return K.table([h for _, h in cols], [[f(r.get(k)) for k, _ in cols] for r in rows])


def bests(data, u):
    out = []
    days = [(v.get("steps"), d, s) for (s, d), v in data.days.items() if v.get("steps")]
    if days:
        v, d, s = max(days)
        out.append(("Most steps in a day", f"{v:,.0f}", f"{d} ({s})"))
    ws = [w for w in data.workouts if w.distance_m]
    if ws:
        w = max(ws, key=lambda w: w.distance_m)
        out.append(("Longest workout by distance", f"{u.d(w.distance_m)} {u.dist}", f"{w.type}, {K.fmt_time(w.start)} ({w.source})"))
    ws = [w for w in data.workouts if w.duration_s]
    if ws:
        w = max(ws, key=lambda w: w.duration_s)
        out.append(("Longest workout by time", K.fmt_dur(w.duration_s), f"{w.type}, {K.fmt_time(w.start)} ({w.source})"))
    sl = [s for s in data.sleeps if s.asleep_min and not s.nap]
    if sl:
        avg = sum(s.asleep_min for s in sl) / len(sl)
        out.append(("Average sleep", f"{avg / 60:.1f} h", f"{len(sl):,} nights"))
    wts = [b for b in data.body if b.weight_kg]
    if len(wts) > 1:
        out.append(("Weight change", f"{u.w(wts[-1].weight_kg - wts[0].weight_kg):+.1f} {u.weight}",
                    f"{u.w(wts[0].weight_kg)} on {wts[0].time.date()} to {u.w(wts[-1].weight_kg)} on {wts[-1].time.date()}"))
    return out


def by_type(data, u):
    agg = collections.OrderedDict()
    for w in data.workouts:
        a = agg.setdefault(w.type or "Workout", [0, 0.0, 0.0])
        a[0] += 1
        a[1] += w.duration_s or 0
        a[2] += w.distance_m or 0
    rows = sorted(agg.items(), key=lambda kv: -kv[1][0])
    return [(t, n, K.fmt_dur(s) if s else "", u.d(m, 1) if m else "") for t, (n, s, m) in rows]


def sources_md(data):
    rows = []
    for label, info in data.sources.items():
        c = data.counts(label)
        if not any(c[k] for k in ("days", "workouts", "sleeps", "body")) and not info.get("notes"):
            continue
        rows.append([label, info.get("kind", ""), f"{c['first'] or '?'} to {c['last'] or '?'}", f"{c['days']:,}",
                     f"{c['workouts']:,}", f"{c['routes']:,}", f"{c['sleeps']:,}", f"{c['body']:,}",
                     info.get("time_zone", "own offsets")])
    return K.table(["Source", "Export", "Dates", "Days", "Workouts", "GPS routes", "Sleeps", "Weigh-ins", "Time zone"], rows)


def notes_md(data):
    lines = [f"- {n}" for n in data.notes]
    for label, info in data.sources.items():
        lines += [f"- **{label}:** {n}" for n in info.get("notes", [])]
    return "\n".join(lines)
