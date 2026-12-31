#!/usr/bin/env python3
"""Make the sample exports in this folder: Apple Health, Strava and Fitbit (Google Takeout).

Everything is invented (a made-up person, "Sample Runner"), written in the same layout, file names,
headers and units as each app's real export, so anyone can try the skill or the MCP server without
sharing their own health data. Deterministic: running it again gives the same files.

    python3 samples/make_samples.py
"""
import io
import math
import os
import random
import zipfile
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
START = date(2026, 9, 1)
DAYS = 90
TZ = timezone(timedelta(hours=-6))  # Mountain daylight time; exports below say so
LAT0, LON0 = 39.7555, -105.2211    # an invented loop near a park, not anyone's home


def zwrite(name, files):
    path = os.path.join(HERE, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, data in sorted(files.items()):
            info = zipfile.ZipInfo(arc, date_time=(2026, 12, 1, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data if isinstance(data, bytes) else data.encode())
    print("wrote", path, os.path.getsize(path), "bytes")


def plan(seed):
    """One shared invented life: daily steps, sleep, weight, and workouts."""
    rnd = random.Random(seed)
    days, workouts = [], []
    weight = 74.0
    for i in range(DAYS):
        d = START + timedelta(days=i)
        weekend = d.weekday() >= 5
        steps = int(rnd.gauss(10500 if weekend else 8200, 1800))
        bed = datetime(d.year, d.month, d.day, 22, 15, tzinfo=TZ) - timedelta(days=1) + timedelta(minutes=rnd.randint(-40, 50))
        asleep = rnd.randint(380, 480)
        weight += rnd.gauss(-0.01, 0.15)
        days.append({"d": d, "steps": max(steps, 1500), "rhr": round(rnd.gauss(56, 2)), "bed": bed,
                     "asleep": asleep, "awake": rnd.randint(15, 45), "weight": round(weight, 1),
                     "hrv": round(rnd.gauss(48, 6), 1)})
        kind = None
        if d.weekday() in (1, 3):
            kind = "Run"
        elif d.weekday() == 5:
            kind = "Ride"
        elif d.weekday() == 6 and i % 2:
            kind = "Hike"
        elif d.weekday() == 0:
            kind = "Strength"
        if kind:
            start = datetime(d.year, d.month, d.day, 7 if kind != "Ride" else 9, rnd.randint(0, 40), tzinfo=TZ)
            km = {"Run": rnd.uniform(5, 12), "Ride": rnd.uniform(25, 60), "Hike": rnd.uniform(7, 14), "Strength": 0}[kind]
            pace = {"Run": 5.6, "Ride": 2.3, "Hike": 13.0}.get(kind)
            mins = round(km * pace) if pace else rnd.randint(35, 55)
            workouts.append({"kind": kind, "start": start, "km": round(km, 2), "min": mins,
                             "hr": rnd.randint(128, 158), "kcal": round(mins * rnd.uniform(8, 11)),
                             "climb": round(km * rnd.uniform(5, 25)) if km else 0})
    return days, workouts


def track(w, step_s=10):
    """A closed loop sized to the workout distance, as (lat, lon, ele, time) points."""
    n = max(int(w["min"] * 60 / step_s), 12)
    r_km = w["km"] / (2 * math.pi)
    pts = []
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        lat = LAT0 + (r_km / 111.0) * math.sin(a)
        lon = LON0 + (r_km / (111.0 * math.cos(math.radians(LAT0)))) * (1 - math.cos(a))
        ele = 1750 + w["climb"] / 2 * (1 - math.cos(a))
        pts.append((lat, lon, ele, w["start"] + timedelta(seconds=k * step_s)))
    return pts


def gpx(w, name):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="Sample" xmlns="http://www.topografix.com/GPX/1/1">',
           f"<trk><name>{name}</name><trkseg>"]
    for lat, lon, ele, t in track(w):
        out.append(f'<trkpt lat="{lat:.6f}" lon="{lon:.6f}"><ele>{ele:.1f}</ele>'
                   f'<time>{t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}</time></trkpt>')
    out.append("</trkseg></trk></gpx>\n")
    return "\n".join(out)


def apple_ts(t):
    return t.strftime("%Y-%m-%d %H:%M:%S -0600")


def apple():
    days, workouts = plan(1)
    hk = {"Run": "Running", "Ride": "Cycling", "Hike": "Hiking", "Strength": "TraditionalStrengthTraining"}
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE HealthData [', ']>', '<HealthData locale="en_US">',
         ' <ExportDate value="2026-12-01 09:00:00 -0700"/>',
         ' <Me HKCharacteristicTypeIdentifierDateOfBirth="" HKCharacteristicTypeIdentifierBiologicalSex="HKBiologicalSexNotSet"/>']
    rec = (' <Record type="{t}" sourceName="{s}" unit="{u}" creationDate="{a}" startDate="{a}" endDate="{b}" value="{v}"/>')
    sl = (' <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Sample Watch" startDate="{a}" endDate="{b}" '
          'value="HKCategoryValueSleepAnalysis{v}"/>')
    files = {}
    for day in days:
        d = day["d"]
        base = datetime(d.year, d.month, d.day, 8, tzinfo=TZ)
        for h, share in ((8, 0.3), (12, 0.3), (17, 0.4)):
            a = base.replace(hour=h)
            st = round(day["steps"] * share)
            x.append(rec.format(t="HKQuantityTypeIdentifierStepCount", s="Sample Watch", u="count",
                                a=apple_ts(a), b=apple_ts(a + timedelta(hours=1)), v=st))
            x.append(rec.format(t="HKQuantityTypeIdentifierDistanceWalkingRunning", s="Sample Watch", u="km",
                                a=apple_ts(a), b=apple_ts(a + timedelta(hours=1)), v=round(st * 0.00075, 3)))
        x.append(rec.format(t="HKQuantityTypeIdentifierRestingHeartRate", s="Sample Watch", u="count/min",
                            a=apple_ts(base), b=apple_ts(base), v=day["rhr"]))
        x.append(rec.format(t="HKQuantityTypeIdentifierBodyMass", s="Sample Scale", u="kg",
                            a=apple_ts(base - timedelta(hours=1)), b=apple_ts(base - timedelta(hours=1)), v=day["weight"]))
        t = day["bed"]
        x.append(sl.format(a=apple_ts(t), b=apple_ts(t + timedelta(minutes=day["asleep"] + day["awake"])), v="InBed"))
        t += timedelta(minutes=day["awake"] // 2)
        for stage, part in (("AsleepCore", 0.35), ("AsleepDeep", 0.15), ("AsleepREM", 0.2), ("AsleepCore", 0.3)):
            m = round(day["asleep"] * part)
            x.append(sl.format(a=apple_ts(t), b=apple_ts(t + timedelta(minutes=m)), v=stage))
            t += timedelta(minutes=m)
        x.append(f' <ActivitySummary dateComponents="{d}" activeEnergyBurned="{400 + day["steps"] // 40}"/>')
    for w in workouts:
        end = w["start"] + timedelta(minutes=w["min"])
        body = [f'  <WorkoutStatistics type="HKQuantityTypeIdentifierHeartRate" startDate="{apple_ts(w["start"])}" '
                f'endDate="{apple_ts(end)}" average="{w["hr"]}" minimum="95" maximum="{w["hr"] + 18}" unit="count/min"/>',
                f'  <WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" startDate="{apple_ts(w["start"])}" '
                f'endDate="{apple_ts(end)}" sum="{w["kcal"]}" unit="kcal"/>']
        if w["km"]:
            dist = "Cycling" if w["kind"] == "Ride" else "WalkingRunning"
            body.append(f'  <WorkoutStatistics type="HKQuantityTypeIdentifierDistance{dist}" startDate="{apple_ts(w["start"])}" '
                        f'endDate="{apple_ts(end)}" sum="{w["km"]}" unit="km"/>')
            rname = f'route_{w["start"].strftime("%Y-%m-%d_%-I.%M%p").lower()}.gpx'
            files["apple_health_export/workout-routes/" + rname] = gpx(w, w["kind"])
            body.append(f'  <WorkoutRoute sourceName="Sample Watch"><FileReference path="/workout-routes/{rname}"/></WorkoutRoute>')
        x.append(f' <Workout workoutActivityType="HKWorkoutActivityType{hk[w["kind"]]}" duration="{w["min"]}" '
                 f'durationUnit="min" sourceName="Sample Watch" startDate="{apple_ts(w["start"])}" endDate="{apple_ts(end)}">')
        x.extend(body)
        x.append(" </Workout>")
    x.append("</HealthData>\n")
    files["apple_health_export/export.xml"] = "\n".join(x)
    files["apple_health_export/export_cda.xml"] = '<?xml version="1.0"?><ClinicalDocument/>'
    zwrite("apple-health-sample.zip", files)


def strava():
    _, workouts = plan(2)
    hdr = ("Activity ID,Activity Date,Activity Name,Activity Type,Activity Description,Elapsed Time,Distance,"
           "Max Heart Rate,Relative Effort,Commute,Activity Private Note,Activity Gear,Filename,Athlete Weight,"
           "Bike Weight,Elapsed Time,Moving Time,Distance,Max Speed,Average Speed,Elevation Gain,Elevation Loss,"
           "Max Heart Rate,Average Heart Rate,Calories\n")
    rows, files = [], {}
    names = {"Run": "Morning Run", "Ride": "Saturday Ride", "Hike": "Sunday Hike", "Strength": "Weight Training"}
    types = {"Run": "Run", "Ride": "Ride", "Hike": "Hike", "Strength": "Weight Training"}
    for n, w in enumerate(workouts):
        aid = 9000000000 + n
        utc = w["start"].astimezone(timezone.utc)
        when = utc.strftime("%b %-d, %Y, %-I:%M:%S %p")
        secs = w["min"] * 60
        fn = f"activities/{aid}.gpx" if w["km"] else ""
        if fn:
            files["export_sample/" + fn] = gpx(w, names[w["kind"]])
        speed = (w["km"] * 1000 / secs) if w["km"] else 0
        rows.append(f'{aid},"{when}",{names[w["kind"]]},{types[w["kind"]]},,{secs},{w["km"]},{w["hr"] + 18},,false,,,'
                    f'{fn},,,{secs},{secs - 60},{w["km"] * 1000:.1f},{speed * 1.6:.1f},{speed:.2f},{w["climb"]},'
                    f'{w["climb"]},{w["hr"] + 18},{w["hr"]},{w["kcal"]}')
    files["export_sample/activities.csv"] = hdr + "\n".join(rows) + "\n"
    files["export_sample/profile.csv"] = "Athlete ID,Email Address,First Name,Last Name,Sex,City,State,Country\n1,,Sample,Runner,,,,\n"
    zwrite("strava-sample.zip", files)


def fitbit():
    days, workouts = plan(3)
    F = "Takeout/Fitbit/"
    G = F + "Global Export Data/"
    P = F + "Physical Activity_GoogleData/"
    files = {F + "Your Profile/Profile.csv": (
        "id,full_name,timezone,height,weight,height_unit,weight_unit,distance_unit\n"
        "SAMPLE01,Sample Runner,America/Denver,175.0,74.0,METRIC,METRIC,METRIC\n")}
    steps, dist, rhr, hrv, wt, sleeps, scores = [], [], [], [], [], [], []
    for day in days:
        d = day["d"]
        for h, share in ((15, 0.3), (19, 0.3), (23, 0.4)):  # UTC hours = 9 am, 1 pm, 5 pm in Denver
            t = f"{d}T{h:02d}:00:00Z"
            st = round(day["steps"] * share)
            steps.append(f"{t},{st},Charge 6")
            dist.append(f"{t},{st * 0.75:.2f},Charge 6")
        rhr.append(f"{d}T00:00:00Z,{day['rhr']},Fitbit App")
        hrv.append(f"{d}T00:00:00Z,{day['hrv']},{day['rhr'] + 2},2.4,{day['hrv'] + 3},Fitbit App")
        if d.weekday() in (0, 3):
            wt.append(f"{d}T13:00:00Z,{int(day['weight'] * 1000)},Fitbit App")
        bed = day["bed"]
        end = bed + timedelta(minutes=day["asleep"] + day["awake"])
        lid = 500000 + len(sleeps)
        a = day["asleep"]
        sleeps.append({"logId": lid, "dateOfSleep": str(d), "startTime": bed.strftime("%Y-%m-%dT%H:%M:%S.000"),
                       "endTime": end.strftime("%Y-%m-%dT%H:%M:%S.000"),
                       "duration": (a + day["awake"]) * 60000, "minutesAsleep": a, "minutesAwake": day["awake"],
                       "timeInBed": a + day["awake"], "efficiency": round(100 * a / (a + day["awake"])),
                       "type": "stages", "mainSleep": True,
                       "levels": {"summary": {"deep": {"count": 4, "minutes": round(a * 0.15)},
                                              "wake": {"count": 18, "minutes": day["awake"]},
                                              "light": {"count": 30, "minutes": round(a * 0.6)},
                                              "rem": {"count": 7, "minutes": round(a * 0.25)}}}})
        scores.append(f"{lid},{end.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')},{70 + a // 30},,,,"
                      f"{round(a * 0.15)},{day['rhr']},0.06")
    files[P + "steps_2026-09-01.csv"] = "timestamp,steps,data source\n" + "\n".join(steps) + "\n"
    files[P + "distance_2026-09-01.csv"] = "timestamp,distance,data source\n" + "\n".join(dist) + "\n"
    files[P + "daily_resting_heart_rate.csv"] = "timestamp,beats per minute,data source\n" + "\n".join(rhr) + "\n"
    files[P + "daily_heart_rate_variability.csv"] = (
        "timestamp,average heart rate variability milliseconds,non rem heart rate beats per minute,entropy,"
        "deep sleep root mean square of successive differences milliseconds,data source\n" + "\n".join(hrv) + "\n")
    files[P + "weight.csv"] = "timestamp,weight grams,data source\n" + "\n".join(wt) + "\n"
    files[F + "Sleep Score/sleep_score.csv"] = (
        "sleep_log_entry_id,timestamp,overall_score,composition_score,revitalization_score,duration_score,"
        "deep_sleep_in_minutes,resting_heart_rate,restlessness\n" + "\n".join(scores) + "\n")
    import json
    by_month = {}
    for s in sleeps:
        by_month.setdefault(s["dateOfSleep"][:7], []).append(s)
    for m, items in by_month.items():
        files[G + f"sleep-{m}-01.json"] = json.dumps(items, indent=1)
    ex = []
    fb = {"Run": ("Run", 90009), "Ride": ("Bike", 90001), "Hike": ("Hike", 90012), "Strength": ("Weights", 2131)}
    for n, w in enumerate(workouts):
        name, tid = fb[w["kind"]]
        e = {"logId": 70000 + n, "activityName": name, "activityTypeId": tid, "averageHeartRate": w["hr"],
             "calories": w["kcal"], "duration": w["min"] * 60000, "activeDuration": w["min"] * 60000,
             "logType": "tracker", "startTime": w["start"].strftime("%m/%d/%y %H:%M:%S"),
             "hasGps": False}
        if w["km"]:
            e.update({"distance": w["km"], "distanceUnit": "Kilometer"})
        ex.append(e)
    files[G + "exercise-0.json"] = json.dumps(ex, indent=1)
    zwrite("fitbit-sample.zip", files)


if __name__ == "__main__":
    apple()
    strava()
    fitbit()
