#!/usr/bin/env python3
"""Write the synthetic test exports in tests/fixtures/ (run once; the outputs are committed).

Every file mirrors the layout, file names, headers and units of a real export of that app, checked
against real exports in December 2026. The values are invented, and so are the people: no real
person's data is in this folder. The real-*.fit / real-*.gpx device files are described in README.md.
"""
import datetime as dt
import gzip
import io
import json
import os
import shutil
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, "..", "skills", "fitness-data-exporter", "scripts"))
from gpxkit import fit_crc  # noqa: E402


def zwrite(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data if isinstance(data, (bytes, str)) else json.dumps(data, indent=2))


def dwrite(root, files):
    shutil.rmtree(root, ignore_errors=True)
    for name, data in files.items():
        p = os.path.join(root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            if not isinstance(data, (bytes, str)):
                data = json.dumps(data, indent=2)
            f.write(data.encode("utf-8") if isinstance(data, str) else data)


# ---------------------------------------------------------------- Fitbit (Google Takeout, 2025 layout)

def fitbit_takeout():
    F = "Takeout/Fitbit/"
    G = F + "Global Export Data/"
    P = F + "Physical Activity_GoogleData/"
    files = {}
    files[F + "Your Profile/Profile.csv"] = (
        "id,full_name,timezone,height,weight,height_unit,weight_unit,distance_unit\n"
        "TEST01,Test Person,America/Denver,175.0,70.0,METRIC,METRIC,METRIC\n")
    # minute steps, UTC. 2025-03-02 01:30Z is 2025-03-01 18:30 in Denver (UTC-7)
    steps_rows = [("2025-03-01T15:00:00Z", 1000), ("2025-03-01T15:01:00Z", 500), ("2025-03-02T01:30:00Z", 250),
                  ("2025-03-02T16:00:00Z", 4000)]
    files[P + "steps_2025-03-01.csv"] = "timestamp,steps,data source\n" + "".join(
        f"{t},{v},Charge 6\n" for t, v in steps_rows)
    files[P + "distance_2025-03-01.csv"] = "timestamp,distance,data source\n" + "".join(
        f"{t},{v * 0.75:.2f},Charge 6\n" for t, v in steps_rows)
    files[P + "calories_2025-03-01.csv"] = "timestamp,calories,data source\n2025-03-01T15:00:00Z,1.20,Fitbit App\n"
    files[P + "floors_2025-03-01.csv"] = "timestamp,floors,data source\n2025-03-01T15:00:00Z,3,Fitbit App\n"
    files[P + "active_minutes_2025-03-01.csv"] = ("timestamp,light,moderate,very,data source\n"
                                                  "2025-03-01T15:00:00Z,1,0,0,Fitbit App\n"
                                                  "2025-03-01T15:01:00Z,0,1,0,Fitbit App\n"
                                                  "2025-03-01T15:02:00Z,0,0,1,Fitbit App\n")
    files[P + "daily_resting_heart_rate.csv"] = ("timestamp,beats per minute,data source\n"
                                                 "2025-03-01T00:00:00Z,61.5,Fitbit App\n"
                                                 "2025-03-02T00:00:00Z,0.0,Fitbit App\n")
    files[P + "daily_heart_rate_variability.csv"] = (
        "timestamp,average heart rate variability milliseconds,non rem heart rate beats per minute,entropy,"
        "deep sleep root mean square of successive differences milliseconds,data source\n"
        "2025-03-02T00:00:00Z,41.2,55.0,2.5,44.0,Fitbit App\n")
    files[P + "weight.csv"] = "timestamp,weight grams,data source\n2025-03-01T14:00:00Z,72500,Fitbit App\n"
    # the older JSON files are in the same Takeout; the CSVs above must win (no double counting)
    files[G + "steps-2025-03-01.json"] = [{"dateTime": "03/01/25 15:00:00", "value": "1000"},
                                          {"dateTime": "03/01/25 15:01:00", "value": "500"}]
    files[G + "sleep-2025-03-01.json"] = [{
        "logId": 111, "dateOfSleep": "2025-03-02", "startTime": "2025-03-01T22:30:00.000",
        "endTime": "2025-03-02T06:30:00.000", "duration": 28800000, "minutesAsleep": 430, "minutesAwake": 50,
        "timeInBed": 480, "efficiency": 90, "type": "stages", "mainSleep": True,
        "levels": {"summary": {"deep": {"count": 4, "minutes": 80}, "wake": {"count": 20, "minutes": 50},
                               "light": {"count": 30, "minutes": 250}, "rem": {"count": 8, "minutes": 100}}}},
        {"logId": 112, "dateOfSleep": "2025-03-02", "startTime": "2025-03-02T14:00:00.000",
         "endTime": "2025-03-02T15:00:00.000", "duration": 3600000, "minutesAsleep": 55, "minutesAwake": 5,
         "timeInBed": 60, "efficiency": 92, "type": "classic", "mainSleep": False,
         "levels": {"summary": {"asleep": {"count": 0, "minutes": 55}, "restless": {"count": 2, "minutes": 5},
                                "awake": {"count": 0, "minutes": 0}}}}]
    files[F + "Sleep Score/sleep_score.csv"] = (
        "sleep_log_entry_id,timestamp,overall_score,composition_score,revitalization_score,duration_score,"
        "deep_sleep_in_minutes,resting_heart_rate,restlessness\n111,2025-03-02T13:30:00Z,83,,,,80,60,0.05\n")
    files[G + "exercise-0.json"] = [
        {"logId": 9001, "activityName": "Run", "activityTypeId": 90009, "averageHeartRate": 150, "calories": 400,
         "duration": 1800000, "activeDuration": 1750000, "steps": 4800, "logType": "tracker",
         "startTime": "03/01/25 16:00:00", "hasGps": True, "distance": 5.0, "distanceUnit": "Kilometer"},
        {"logId": 9002, "activityName": "Walk", "activityTypeId": 90013, "calories": 100, "duration": 1200000,
         "activeDuration": 1200000, "steps": 1500, "logType": "auto_detected", "startTime": "03/02/25 01:00:00",
         "hasGps": False}]
    files[G + "weight-2025-03-01.json"] = [{"logId": 1, "weight": 159.8, "bmi": 23.7, "date": "03/01/25",
                                            "time": "07:00:00", "source": "API"}]
    zwrite(os.path.join(FX, "fitbit-takeout.zip"), files)


def fitbit_archive():
    """The older fitbit.com account archive: JSON by category, local times, weight in kg."""
    R = "TestPerson/"
    files = {
        R + "Physical Activity/steps-2021-06-01.json": [{"dateTime": "06/01/21 08:00:00", "value": "3000"},
                                                        {"dateTime": "06/01/21 23:59:00", "value": "10"},
                                                        {"dateTime": "06/02/21 08:00:00", "value": "6000"}],
        R + "Physical Activity/distance-2021-06-01.json": [{"dateTime": "06/01/21 08:00:00", "value": "230000"}],
        R + "Physical Activity/very_active_minutes-2021-06-01.json": [{"dateTime": "06/01/21 00:00:00", "value": "12"}],
        R + "Physical Activity/moderately_active_minutes-2021-06-01.json": [
            {"dateTime": "06/01/21 00:00:00", "value": "8"}],
        R + "Physical Activity/resting_heart_rate-2021-06-01.json": [
            {"dateTime": "06/01/21 00:00:00", "value": {"date": "06/01/21", "value": 58.4, "error": 7.1}},
            {"dateTime": "06/02/21 00:00:00", "value": {"date": None, "value": 0.0, "error": 0.0}}],
        R + "Physical Activity/exercise-0.json": [
            {"logId": 1, "activityName": "Bike", "calories": 300, "duration": 3600000, "activeDuration": 3500000,
             "startTime": "06/01/21 18:00:00", "distance": 10.0, "distanceUnit": "Mile", "averageHeartRate": 130}],
        R + "Sleep/sleep-2021-06-01.json": [
            {"logId": 5, "dateOfSleep": "2021-06-02", "startTime": "2021-06-01T23:00:00.000",
             "endTime": "2021-06-02T07:00:00.000", "minutesAsleep": 450, "minutesAwake": 30, "timeInBed": 480,
             "efficiency": 94, "type": "classic", "mainSleep": True,
             "levels": {"summary": {"asleep": {"minutes": 450}, "restless": {"minutes": 20},
                                    "awake": {"minutes": 10}}}}],
        R + "Personal & Account/weight-2021-06-01.json": [{"logId": 2, "weight": 80.0, "bmi": 26.1,
                                                          "date": "06/01/21", "time": "07:30:00"}],
        R + "Personal & Account/fat-2021-06-01.json": [{"logId": 3, "fat": 21.5, "date": "06/01/21",
                                                       "time": "07:30:00"}],
    }
    dwrite(os.path.join(FX, "fitbit-archive"), files)


# ---------------------------------------------------------------- Samsung Health

def samsung():
    R = "samsunghealth_test_20260101120000/"
    ts = "20260101120000"

    def csvf(kind, header, rows):
        return f"com.samsung.{kind},6311013,7\n" + ",".join(header) + ",\n" + "".join(
            ",".join(str(x) for x in r) + ",\n" for r in rows)
    day = lambda d: int(dt.datetime(*d).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    files = {}
    files[R + f"com.samsung.shealth.step_daily_trend.{ts}.csv"] = csvf(
        "shealth.step_daily_trend",
        ["binning_data", "update_time", "create_time", "source_pkg_name", "source_type", "count", "speed",
         "distance", "calorie", "deviceuuid", "pkg_name", "datauuid", "day_time"],
        [["", "", "", "com.sec.android.app.shealth", -2, 8000, 1.2, 6100.5, 310.2, "VfS0qUERdZ", "", "a1", day((2025, 5, 1))],
         ["", "", "", "com.sec.android.app.shealth", 0, 5000, 1.2, 3800.0, 200.0, "phone1", "", "a2", day((2025, 5, 1))],
         ["", "", "", "com.sec.android.app.shealth", 18, 6000, 1.2, 4500.0, 230.0, "watch1", "", "a3", day((2025, 5, 1))],
         ["", "", "", "com.sec.android.app.shealth", -2, 12000, 1.2, 9000.0, 450.0, "VfS0qUERdZ", "", "a4", day((2025, 5, 2))]])
    ex_head = ["title", "total_calorie", "com.samsung.health.exercise.duration",
               "com.samsung.health.exercise.location_data", "com.samsung.health.exercise.start_time",
               "com.samsung.health.exercise.exercise_type", "com.samsung.health.exercise.mean_heart_rate",
               "com.samsung.health.exercise.max_heart_rate", "com.samsung.health.exercise.distance",
               "com.samsung.health.exercise.calorie", "com.samsung.health.exercise.time_offset",
               "com.samsung.health.exercise.altitude_gain", "com.samsung.health.exercise.end_time",
               "com.samsung.health.exercise.datauuid"]
    files[R + f"com.samsung.shealth.exercise.{ts}.csv"] = csvf("shealth.exercise", ex_head, [
        ["Morning run", 0.1, 1800000, "ex1.com.samsung.health.exercise.location_data.json", "2025-05-01 05:00:00.000",
         1002, 155.0, 172.0, 5012.5, 350.5, "UTC+0200", 21.0, "2025-05-01 05:30:00.000", "ex1"],
        ["", 0.1, 600000, "", "2025-05-02 16:00:00.000", 0, 0, 0, 0, 60.0, "UTC+0200", 0, "2025-05-02 16:10:00.000", "ex2"]])
    files[R + "jsons/com.samsung.shealth.exercise/e/ex1.com.samsung.health.exercise.location_data.json"] = [
        {"start_time": day((2025, 5, 1)) + 5 * 3600000 + i * 60000, "latitude": 48.85 + i * 0.001,
         "longitude": 2.35, "altitude": 35.0 + i} for i in range(12)]
    files[R + f"com.samsung.shealth.sleep.{ts}.csv"] = csvf("shealth.sleep", [
        "efficiency", "sleep_score", "sleep_duration", "com.samsung.health.sleep.start_time",
        "com.samsung.health.sleep.time_offset", "com.samsung.health.sleep.end_time", "com.samsung.health.sleep.datauuid"],
        [[91.0, 82, 420, "2025-04-30 21:00:00.000", "UTC+0200", "2025-05-01 05:00:00.000", "sl1"],
         [0, 0, "", "2025-05-02 11:00:00.000", "UTC+0200", "2025-05-02 11:40:00.000", "sl2"]])
    files[R + f"com.samsung.health.sleep_stage.{ts}.csv"] = csvf("health.sleep_stage", [
        "start_time", "sleep_id", "stage", "time_offset", "end_time"], [
        ["2025-04-30 21:00:00.000", "sl1", 40002, "UTC+0200", "2025-04-30 23:00:00.000"],
        ["2025-04-30 23:00:00.000", "sl1", 40003, "UTC+0200", "2025-05-01 00:30:00.000"],
        ["2025-05-01 00:30:00.000", "sl1", 40001, "UTC+0200", "2025-05-01 01:00:00.000"],
        ["2025-05-01 01:00:00.000", "sl1", 40004, "UTC+0200", "2025-05-01 02:30:00.000"],
        ["2025-05-01 02:30:00.000", "sl1", 40002, "UTC+0200", "2025-05-01 05:00:00.000"]])
    files[R + f"com.samsung.health.weight.{ts}.csv"] = csvf("health.weight", [
        "start_time", "height", "weight", "body_fat", "skeletal_muscle_mass", "time_offset"],
        [["2025-05-01 05:45:00.000", 180.0, 75.3, 18.2, 34.1, "UTC+0200"]])
    dwrite(os.path.join(FX, "samsung"), files)


# ---------------------------------------------------------------- Google Fit

def googlefit():
    T = "Takeout/Fit/"
    tcx = ('<?xml version="1.0" encoding="UTF-8"?>\n<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/'
           'TrainingCenterDatabase/v2"><Activities><Activity Sport="Running"><Id>2024-03-31T01:29:00Z</Id>'
           '<Lap StartTime="2024-03-31T01:29:00Z"><TotalTimeSeconds>2700</TotalTimeSeconds><DistanceMeters>6000'
           '</DistanceMeters><Calories>420</Calories><Track>'
           + "".join(f'<Trackpoint><Time>2024-03-31T01:{29 + i:02d}:00Z</Time><Position><LatitudeDegrees>'
                     f'{12.97 + i * 0.002}</LatitudeDegrees><LongitudeDegrees>77.59</LongitudeDegrees></Position>'
                     f'<AltitudeMeters>{900 + i}</AltitudeMeters><HeartRateBpm><Value>{140 + i}</Value></HeartRateBpm>'
                     '</Trackpoint>' for i in range(12))
           + '</Track></Lap></Activity></Activities></TrainingCenterDatabase>\n')
    part = lambda t0, secs, m, lat: (
        f'<Activity Sport="Other"><Id>{t0}</Id><Lap StartTime="{t0}"><TotalTimeSeconds>{secs}</TotalTimeSeconds>'
        f'<DistanceMeters>{m}</DistanceMeters><Track>'
        + "".join(f'<Trackpoint><Time>{t0[:14]}{int(t0[14:16]) + i:02d}:00Z</Time><Position><LatitudeDegrees>'
                  f'{lat + i * 0.001}</LatitudeDegrees><LongitudeDegrees>77.6</LongitudeDegrees></Position>'
                  '</Trackpoint>' for i in range(3))
        + '</Track></Lap></Activity>')
    walk2 = ('<?xml version="1.0" encoding="UTF-8"?>\n<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/'
             'TrainingCenterDatabase/v2"><Activities>' + part("2024-04-02T12:30:00Z", 300, 400, 12.9)
             + part("2024-04-02T12:40:00Z", 720, 900, 12.95) + '</Activities></TrainingCenterDatabase>\n')
    files = {
        T + "Daily activity metrics/Daily activity metrics.csv":
            "Date,Move Minutes count,Calories (kcal),Distance (m),Heart Points,Heart Minutes,Average heart rate (bpm),"
            "Max heart rate (bpm),Min heart rate (bpm),Step count,Average weight (kg),Max weight (kg),Min weight (kg)\n"
            "2024-03-30,45,2100.5,3200.25,20,15,,,,4300,,,\n2024-03-31,80,2400,7400,60,50,95,170,55,9100,68.4,68.4,68.4\n",
        T + "Daily activity metrics/2024-03-31.csv": "Start time,End time,Calories (kcal),Distance (m),Step count\n"
                                                     "00:00:00.000+05:30,00:15:00.000+05:30,20,,\n",
        T + "All Sessions/2024-03-31T06_59_00+05_30_RUNNING.json": {
            "fitnessActivity": "running", "startTime": "2024-03-31T01:29:00Z", "endTime": "2024-03-31T02:14:00Z",
            "duration": "2700s", "aggregate": [{"metricName": "com.google.calories.expended", "floatValue": 410.0},
                                               {"metricName": "com.google.step_count.delta", "intValue": 6200},
                                               {"metricName": "com.google.distance.delta", "floatValue": 5980.5}]},
        T + "All Sessions/2024-03-30T19_00_00+05_30_YOGA.json": {
            "fitnessActivity": "yoga", "startTime": "2024-03-30T13:30:00Z", "endTime": "2024-03-30T14:00:00Z",
            "duration": "1800s", "aggregate": [{"metricName": "com.google.calories.expended", "floatValue": 90.0}]},
        T + "Activities/2024-03-31T06_59_00+05_30_PT45M_Running.tcx": tcx,
        # Low Accuracy walk split into two <Activity> parts at a pause (5:00 + 12:00, 400 m + 900 m)
        T + "Activities/Low Accuracy/2024-04-02T18_00_00+05_30_PT17M_Walking.tcx": walk2,
    }
    zwrite(os.path.join(FX, "googlefit-takeout.zip"), files)


# ---------------------------------------------------------------- Garmin

def garmin():
    D = "DI_CONNECT/"
    with open(os.path.join(FX, "real-edge-820-bike.fit"), "rb") as f:
        fit = f.read()
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("test@example.com_7777.fit", fit)
        z.writestr("test@example.com_8888.fit", no_gps_fit())
    ms = lambda *a: int(dt.datetime(*a).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    acts = [{"summarizedActivitiesExport": [
        {"activityId": 1, "name": "Morning ride", "activityType": "road_biking", "startTimeGmt": float(ms(2017, 6, 12, 16, 10, 15)),
         "startTimeLocal": float(ms(2017, 6, 12, 18, 10, 15)), "duration": 64524.0, "elapsedDuration": 64524.0,
         "movingDuration": 64524.0, "distance": 45712.0, "elevationGain": 0.0, "calories": 33.47,
         "avgHr": 120.0, "maxHr": 140.0},
        {"activityId": 2, "name": "Treadmill", "activityType": "treadmill_running",
         "startTimeGmt": float(ms(2024, 2, 1, 13, 0)), "startTimeLocal": float(ms(2024, 2, 1, 6, 0)),
         "duration": 1800000.0, "distance": 500000.0, "calories": 1464.4, "avgHr": 150.0, "steps": 5200.0}]}]
    # totalDistanceMeters includes activity distance (rides); wellnessDistanceMeters is the steps distance
    uds = [{"calendarDate": "2024-02-01", "totalSteps": 9000, "totalDistanceMeters": 52000, "wellnessDistanceMeters": 7000,
            "totalKilocalories": 2500.0, "activeKilocalories": 600.0, "restingHeartRate": 52,
            "moderateIntensityMinutes": 10, "vigorousIntensityMinutes": 25,
            "wellnessStartTimeGmt": "2024-02-01T07:00:00.0", "wellnessStartTimeLocal": "2024-02-01T00:00:00.0",
            "allDayStress": {"aggregatorList": [{"type": "TOTAL", "averageStressLevel": 31}]},
            "bodyBattery": {"bodyBatteryStatList": [{"bodyBatteryStatType": "HIGHEST", "statsValue": 88}]}}]
    sleep = [{"sleepStartTimestampGMT": "2024-02-01T05:30:00.0", "sleepEndTimestampGMT": "2024-02-01T13:30:00.0",
              "calendarDate": "2024-02-01", "deepSleepSeconds": 5400, "lightSleepSeconds": 16200,
              "remSleepSeconds": 6000, "awakeSleepSeconds": 1200, "sleepScores": {"overallScore": 81}}]
    files = {
        D + "DI-Connect-Fitness/test_0_summarizedActivities.json": acts,
        # an older overlapping file with a partial copy of the same day: the fuller row wins
        D + "DI-Connect-Aggregator/UDSFile_2023-10-01_2024-02-01.json": [
            {"calendarDate": "2024-02-01", "totalSteps": 270, "wellnessDistanceMeters": 200}],
        D + "DI-Connect-Aggregator/UDSFile_2024-01-01_2024-04-10.json": uds,
        D + "DI-Connect-Wellness/2024-01-01_2024-04-10_test_sleepData.json": sleep,
        D + "DI-Connect-Uploaded-Files/UploadedFiles_0-_Part1.zip": inner.getvalue(),
        D + "DI-GOLF/Golf-SCORECARD_RAWDATA-1.fit": no_gps_fit(),
    }
    zwrite(os.path.join(FX, "garmin-export.zip"), files)
    # some exports have numbered activity files and no DI_CONNECT parent folder
    zwrite(os.path.join(FX, "garmin-numbered.zip"), {
        "DI-Connect-Fitness/summarizedActivities1.json": [{"summarizedActivitiesExport": acts[0]["summarizedActivitiesExport"][1:]}],
        "DI-Connect-Fitness/summarizedActivities2.json": [{"summarizedActivitiesExport": acts[0]["summarizedActivitiesExport"][:1]}]})


def no_gps_fit():
    """A FIT activity with only a session summary (indoor strength workout), 2024-03-05 17:00 UTC."""
    def definition(local, gnum, fields):
        out = bytes([0x40 | local, 0, 0]) + struct.pack("<H", gnum) + bytes([len(fields)])
        return out + b"".join(bytes(f) for f in fields)
    t0 = int((dt.datetime(2024, 3, 5, 17, 0) - dt.datetime(1989, 12, 31)).total_seconds())
    body = definition(0, 0, [(0, 1, 0x00), (4, 4, 0x86)]) + bytes([0]) + struct.pack("<BI", 4, t0)
    # session: timestamp, start_time, sport, sub_sport, elapsed(ms), timer(ms), calories, avg hr, max hr
    body += definition(1, 18, [(253, 4, 0x86), (2, 4, 0x86), (5, 1, 0x00), (6, 1, 0x00), (7, 4, 0x86),
                               (8, 4, 0x86), (11, 2, 0x84), (16, 1, 0x02), (17, 1, 0x02)])
    body += bytes([1]) + struct.pack("<IIBBIIHBB", t0 + 2700, t0, 10, 20, 2700000, 2600000, 310, 118, 161)
    head = struct.pack("<BBHI4s", 14, 0x20, 2132, len(body), b".FIT")
    head += struct.pack("<H", fit_crc(head))
    data = head + body
    return data + struct.pack("<H", fit_crc(data))


# ---------------------------------------------------------------- Apple Health

def apple():
    with open(os.path.join(FX, "real-friday-evening-run.gpx"), "rb") as f:
        route = f.read()
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE HealthData [', ']>', '<HealthData locale="en_US">',
         ' <ExportDate value="2025-05-10 09:00:00 -0700"/>']
    rec = ('<Record type="{t}" sourceName="{s}" unit="{u}" creationDate="{a}" startDate="{a}" endDate="{b}" '
           'value="{v}"/>')
    for s, v in (("Test iPhone", 6000), ("Test Watch", 7500)):
        x.append(rec.format(t="HKQuantityTypeIdentifierStepCount", s=s, u="count", a="2025-05-02 08:00:00 -0700",
                            b="2025-05-02 09:00:00 -0700", v=v))
        x.append(rec.format(t="HKQuantityTypeIdentifierDistanceWalkingRunning", s=s, u="mi",
                            a="2025-05-02 08:00:00 -0700", b="2025-05-02 09:00:00 -0700", v=v / 2000))
    x.append(rec.format(t="HKQuantityTypeIdentifierActiveEnergyBurned", s="Test Watch", u="kJ",
                        a="2025-05-02 08:00:00 -0700", b="2025-05-02 09:00:00 -0700", v=2092))
    x.append(rec.format(t="HKQuantityTypeIdentifierRestingHeartRate", s="Test Watch", u="count/min",
                        a="2025-05-02 07:00:00 -0700", b="2025-05-02 07:00:00 -0700", v=57))
    x.append(rec.format(t="HKQuantityTypeIdentifierOxygenSaturation", s="Test Watch", u="%",
                        a="2025-05-02 03:00:00 -0700", b="2025-05-02 03:00:00 -0700", v=0.97))
    x.append(rec.format(t="HKQuantityTypeIdentifierBodyMass", s="Scale", u="lb",
                        a="2025-05-02 07:10:00 -0700", b="2025-05-02 07:10:00 -0700", v=165.0))
    x.append(rec.format(t="HKQuantityTypeIdentifierBodyFatPercentage", s="Scale", u="%",
                        a="2025-05-02 07:10:00 -0700", b="2025-05-02 07:10:00 -0700", v=0.195))
    sl = ('<Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="{s}" startDate="{a}" endDate="{b}" '
          'value="HKCategoryValueSleepAnalysis{v}"/>')
    for a, b, v in (("2025-05-01 22:30", "2025-05-02 06:40", "InBed"), ("2025-05-01 22:50", "2025-05-02 01:00", "AsleepCore"),
                    ("2025-05-02 01:00", "2025-05-02 02:00", "AsleepDeep"), ("2025-05-02 02:00", "2025-05-02 02:20", "Awake"),
                    ("2025-05-02 02:20", "2025-05-02 04:00", "AsleepREM"), ("2025-05-02 04:00", "2025-05-02 06:30", "AsleepCore")):
        x.append(sl.format(s="Test Watch", a=a + ":00 -0700", b=b + ":00 -0700", v=v))
    x.append(sl.format(s="Test iPhone", a="2025-05-01 23:00:00 -0700", b="2025-05-02 06:00:00 -0700",
                       v="AsleepUnspecified"))
    x.append('<Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30" durationUnit="min" '
             'sourceName="Test Watch" startDate="2025-05-02 08:51:15 -0700" endDate="2025-05-02 09:21:15 -0700">\n'
             '  <WorkoutStatistics type="HKQuantityTypeIdentifierHeartRate" startDate="x" endDate="x" average="148" '
             'minimum="90" maximum="171" unit="count/min"/>\n'
             '  <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" startDate="x" endDate="x" '
             'sum="3.1" unit="mi"/>\n'
             '  <WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" startDate="x" endDate="x" '
             'sum="300" unit="kcal"/>\n'
             '  <WorkoutRoute sourceName="Test Watch"><FileReference path="/workout-routes/route_2025-05-02_8.51am.gpx"/>'
             '</WorkoutRoute>\n</Workout>')
    x.append('<Workout workoutActivityType="HKWorkoutActivityTypeTraditionalStrengthTraining" duration="45" '
             'durationUnit="min" totalEnergyBurned="200" totalEnergyBurnedUnit="kcal" sourceName="Test Watch" '
             'startDate="2025-05-03 18:00:00 -0700" endDate="2025-05-03 18:45:00 -0700"/>')
    x.append('<ActivitySummary dateComponents="2025-05-02" activeEnergyBurned="500"/>')
    x.append("</HealthData>\n")
    zwrite(os.path.join(FX, "apple-health-export.zip"), {
        "apple_health_export/export.xml": "\n".join(x),
        "apple_health_export/export_cda.xml": '<?xml version="1.0"?><ClinicalDocument/>',
        "apple_health_export/workout-routes/route_2025-05-02_8.51am.gpx": route})
    # older exports: no FileReference in export.xml (routes matched by start time), plus one route with no workout
    old = "\n".join(x).replace(
        '  <WorkoutRoute sourceName="Test Watch"><FileReference path="/workout-routes/route_2025-05-02_8.51am.gpx"/>'
        '</WorkoutRoute>\n', "")
    other = route.replace(b"2025-05-02T15:", b"2025-05-09T15:")
    zwrite(os.path.join(FX, "apple-health-export-old.zip"), {
        "apple_health_export/export.xml": old,
        "apple_health_export/workout-routes/route_2025-05-02_8.51am.gpx": route,
        "apple_health_export/workout-routes/route_2025-05-09_8.51am.gpx": other})
    # just the workout-routes folder, without export.xml
    zwrite(os.path.join(FX, "apple-routes-only.zip"), {"workout-routes/route_2025-05-02_8.51am.gpx": route})


# ---------------------------------------------------------------- Oura, WHOOP, Strava

def oura():
    A = "oura-export/App Data/"
    files = {
        A + "dailyactivity.csv": "id;active_calories;contributors;day;equivalent_walking_distance;high_activity_time;"
                                 "medium_activity_time;score;steps;total_calories\n"
                                 'a1;410;{"stay_active": 80};2025-09-14;9000;1200;1800;88;8123;2600\n',
        A + "dailysleep.csv": 'id;day;score;timestamp;contributors\ns1;2025-09-14;84;2025-09-14T00:00:00.000-06:00;{"rem_sleep": 70}\n',
        A + "dailyreadiness.csv": "id;day;score;temperature_deviation;timestamp;contributors\n"
                                  "r1;2025-09-14;77;-0.1;2025-09-14T00:00:00.000-06:00;{}\n",
        A + "sleepmodel.csv": "id;average_breath;average_heart_rate;average_hrv;awake_time;bedtime_end;bedtime_start;day;"
                              "deep_sleep_duration;efficiency;latency;light_sleep_duration;lowest_heart_rate;"
                              "rem_sleep_duration;time_in_bed;total_sleep_duration;type\n"
                              "m1;15.1;58.2;45;2400;2025-09-14T06:30:00.000-06:00;2025-09-13T22:00:00.000-06:00;"
                              "2025-09-14;5400;92;300;14400;50;6600;30600;26400;long_sleep\n"
                              "m2;15.0;60;40;300;2025-09-14T15:40:00.000-06:00;2025-09-14T15:00:00.000-06:00;"
                              "2025-09-14;0;88;100;1800;55;300;2400;2100;late_nap\n",
        A + "workout.csv": "id;activity;calories;day;distance;end_datetime;intensity;label;source;start_datetime\n"
                           "w1;strengthTraining;150.5;2025-09-14;;2025-09-14T18:40:00.000-06:00;moderate;;manual;"
                           "2025-09-14T18:00:00.000-06:00\n",
        A + "dailyspo2.csv": 'id;day;spo2_percentage;breathing_disturbance_index\no1;2025-09-14;{"average": 96.4};3\n',
    }
    dwrite(os.path.join(FX, "oura"), files)


def whoop():
    files = {
        "physiological_cycles.csv": "Cycle start time,Cycle end time,Cycle timezone,Recovery score %,Resting heart rate (bpm),"
                                    "Heart rate variability (ms),Skin temp (celsius),Blood oxygen %,Day Strain,"
                                    "Energy burned (cal),Max HR (bpm),Average HR (bpm),Sleep onset,Wake onset\n"
                                    "2025-08-08 22:10:00,2025-08-09 22:05:00,UTC-07:00,67,52,68.4,33.2,96.5,14.2,2410,178,"
                                    "96,2025-08-08 22:15:00,2025-08-09 06:05:00\n",
        "sleeps.csv": "Cycle start time,Cycle end time,Cycle timezone,Sleep onset,Wake onset,Sleep performance %,"
                      "Respiratory rate (rpm),Asleep duration (min),In bed duration (min),Light sleep duration (min),"
                      "Deep (SWS) duration (min),REM duration (min),Awake duration (min),Sleep need (min),"
                      "Sleep debt (min),Sleep efficiency %,Sleep consistency %,Nap\n"
                      "2025-08-08 22:10:00,2025-08-09 22:05:00,UTC-07:00,2025-08-08 22:15:00,2025-08-09 06:05:00,88,"
                      "14.8,415,470,210,95,110,55,472,45,88.3,74,false\n",
        "workouts.csv": "Cycle start time,Cycle end time,Cycle timezone,Workout start time,Workout end time,Duration (min),"
                        "Activity name,Activity Strain,Energy burned (cal),Max HR (bpm),Average HR (bpm),Distance (meters)\n"
                        "2025-08-08 22:10:00,2025-08-09 22:05:00,UTC-07:00,2025-08-09 18:00:00,2025-08-09 18:42:00,42,"
                        "Running,11.4,412,178,142,6000\n",
    }
    dwrite(os.path.join(FX, "whoop"), files)


def strava():
    with open(os.path.join(FX, "real-elemnt-bolt.fit"), "rb") as f:
        fit = f.read()          # starts 2017-08-21 08:18 UTC
    csv = ("Activity ID,Activity Date,Activity Name,Activity Type,Activity Description,Elapsed Time,Distance,"
           "Max Heart Rate,Relative Effort,Commute,Activity Private Note,Activity Gear,Filename,Athlete Weight,"
           "Bike Weight,Elapsed Time,Moving Time,Distance,Max Speed,Average Speed,Elevation Gain,Elevation Loss,"
           "Max Heart Rate,Average Heart Rate,Calories\n"
           '111,"Aug 21, 2017, 8:18:00 AM",Lunch Ride,Ride,,140,0.96,,,false,,,activities/111.fit.gz,,,140,132,'
           "963.6,9.0,7.1,4,4,,,\n"
           '222,"Jan 5, 2023, 3:04:05 PM",Evening Run,Run,,1800,5.01,,,false,,,activities/222.gpx,,,1800,1750,'
           "5012.0,4.0,2.86,30,30,,,350\n")
    zwrite(os.path.join(FX, "strava-export.zip"), {"export_123/activities.csv": csv,
                                                   "export_123/activities/111.fit.gz": gzip.compress(fit, mtime=0)})


def main():
    os.makedirs(FX, exist_ok=True)
    for f in (fitbit_takeout, fitbit_archive, samsung, googlefit, garmin, apple, oura, whoop, strava):
        f()
    with open(os.path.join(FX, "indoor-strength.fit"), "wb") as fh:
        fh.write(no_gps_fit())
    with open(os.path.join(FX, "not-an-export.txt"), "w") as fh:
        fh.write("hello\n")
    print("fixtures written to", FX)


if __name__ == "__main__":
    main()
