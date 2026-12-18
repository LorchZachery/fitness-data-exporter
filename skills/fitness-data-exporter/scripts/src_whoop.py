"""WHOOP: app > More > App Settings > Data Export. A zip of physiological_cycles.csv, sleeps.csv,
workouts.csv and journal_entries.csv. Times are local, with the zone in 'Cycle timezone'.
"""
import fitkit as K

LABEL = "WHOOP"
NAMES = ("physiological_cycles.csv", "sleeps.csv", "workouts.csv")


def detect(bundle, opts):
    out = []
    for e in bundle.entries:
        if e.base.lower() in NAMES:
            h = e.head(300).decode("utf-8", "ignore")
            if "Cycle start time" in h:
                out.append(e)
    return out


def read(bundle, data, opts, entries):
    data.source(LABEL, files=len(entries), kind="App data export")
    for e in entries:
        opts["used"].add(e.name)
        _, rows = e.dicts()
        b = e.base.lower()
        for r in rows:
            if b == "physiological_cycles.csv":
                wake = K.parse_dt(r.get("Wake onset")) or K.parse_dt(r.get("Cycle start time"))
                d = wake.date() if wake else None
                data.set_day(LABEL, d, readiness=r.get("Recovery score %"), resting_hr=r.get("Resting heart rate (bpm)"),
                             hrv_ms=r.get("Heart rate variability (ms)"), spo2_pct=r.get("Blood oxygen %"),
                             strain=r.get("Day Strain"), calories_total=r.get("Energy burned (cal)"),
                             resp_rate=r.get("Respiratory rate (rpm)"))
            elif b == "sleeps.csv":
                st, en = K.parse_dt(r.get("Sleep onset")), K.parse_dt(r.get("Wake onset"))
                if not st or not en:
                    continue
                data.sleeps.append(K.Sleep(
                    LABEL, start=st, end=en, asleep_min=K.num(r.get("Asleep duration (min)")),
                    in_bed_min=K.num(r.get("In bed duration (min)")), deep_min=K.num(r.get("Deep (SWS) duration (min)")),
                    light_min=K.num(r.get("Light sleep duration (min)")), rem_min=K.num(r.get("REM duration (min)")),
                    awake_min=K.num(r.get("Awake duration (min)")), efficiency=K.num(r.get("Sleep efficiency %")),
                    score=K.num(r.get("Sleep performance %")), nap=(r.get("Nap") or "").lower() == "true"))
            else:
                st = K.parse_dt(r.get("Workout start time"))
                if not st:
                    continue
                data.workouts.append(K.Workout(
                    LABEL, st, end=K.parse_dt(r.get("Workout end time")), type=r.get("Activity name") or "Workout",
                    duration_s=(K.num(r.get("Duration (min)")) or 0) * 60 or None,
                    calories=K.num(r.get("Energy burned (cal)")), avg_hr=K.num(r.get("Average HR (bpm)")),
                    max_hr=K.num(r.get("Max HR (bpm)")), distance_m=K.num(r.get("Distance (meters)")) or None))
