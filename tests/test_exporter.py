"""Tests for fitness-data-exporter. Run: python3 -m unittest discover -s tests -v

Fixtures are made by tests/make_fixtures.py (synthetic exports with each app's real layout and units)
plus real device FIT/GPX files described in tests/fixtures/README.md.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(ROOT, "skills", "fitness-data-exporter")
SCRIPTS = os.path.join(SKILL, "scripts")
FX = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)

import fitkit as K  # noqa: E402
import outputs as O  # noqa: E402

D = dt.date


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fx(name):
    return os.path.join(FX, name)


def load(*names, tz=None, routes=True):
    data, _ = K.load([fx(n) for n in names], tz=tz, routes=routes)
    return data


def run(script, *args):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def day(data, src, date):
    return data.days.get((src, date), {})


class TestFitbit(unittest.TestCase):
    def test_takeout_minutes_go_to_local_days(self):
        d = load("fitbit-takeout.zip")
        # 01:30 UTC on Mar 2 is 18:30 on Mar 1 in America/Denver (from Profile.csv)
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 1))["steps"], 1750)
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 2))["steps"], 4000)
        self.assertAlmostEqual(day(d, "Fitbit", D(2025, 3, 1))["distance_m"], 1312.5, 1)
        self.assertEqual(d.sources["Fitbit"]["time_zone"], "America/Denver")

    def test_new_csvs_win_over_json_no_double_count(self):
        d = load("fitbit-takeout.zip")
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 1))["steps"], 1750)   # JSON alone would add 1,500 more

    def test_tz_override(self):
        d = load("fitbit-takeout.zip", tz="UTC")
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 1))["steps"], 1500)
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 2))["steps"], 4250)

    def test_zero_resting_hr_is_missing(self):
        d = load("fitbit-takeout.zip")
        self.assertEqual(day(d, "Fitbit", D(2025, 3, 1))["resting_hr"], 61.5)
        self.assertNotIn("resting_hr", day(d, "Fitbit", D(2025, 3, 2)))

    def test_takeout_exercise_times_are_utc_sleep_times_local(self):
        # real Takeouts: sleep windows read as local hold almost no steps, read as UTC thousands
        d = load("fitbit-takeout.zip")
        main = [s for s in d.sleeps if not s.nap][0]
        self.assertEqual(main.start, dt.datetime(2025, 3, 1, 22, 30))
        self.assertEqual(main.night, D(2025, 3, 2))
        self.assertEqual((main.deep_min, main.rem_min, main.score), (80, 100, 83))
        self.assertTrue([s for s in d.sleeps if s.nap])
        run_ = [w for w in d.workouts if w.type == "Run"][0]
        self.assertEqual(run_.start, dt.datetime(2025, 3, 1, 9, 0))
        self.assertEqual(run_.distance_m, 5000)
        self.assertIn("GPS route not included in the export", run_.notes)

    def test_weight_grams(self):
        d = load("fitbit-takeout.zip")
        self.assertEqual([(b.time, b.weight_kg) for b in d.body], [(dt.datetime(2025, 3, 1, 7, 0), 72.5)])

    def test_old_archive_local_times_miles_and_fat(self):
        d = load("fitbit-archive")
        self.assertEqual(day(d, "Fitbit", D(2021, 6, 1))["steps"], 3010)
        self.assertEqual(day(d, "Fitbit", D(2021, 6, 1))["distance_m"], 2300)
        self.assertEqual(day(d, "Fitbit", D(2021, 6, 1))["active_min"], 20)
        w = d.workouts[0]
        self.assertEqual(w.start, dt.datetime(2021, 6, 1, 18, 0))
        self.assertAlmostEqual(w.distance_m, 16093.44, 1)
        self.assertEqual(d.sleeps[0].start, dt.datetime(2021, 6, 1, 23, 0))
        b = d.body[0]
        self.assertEqual((b.weight_kg, b.body_fat_pct), (80.0, 21.5))

    def test_unzipped_takeout_fitbit_folder_without_googledata(self):
        # pre-2025 Takeouts have no _GoogleData folders; passing Takeout/Fitbit must still read exercise as UTC
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        zipfile.ZipFile(fx("fitbit-takeout.zip")).extractall(tmp)
        shutil.rmtree(os.path.join(tmp, "Takeout", "Fitbit", "Physical Activity_GoogleData"))
        d, _ = K.load([os.path.join(tmp, "Takeout", "Fitbit")])
        self.assertEqual([w for w in d.workouts if w.type == "Run"][0].start, dt.datetime(2025, 3, 1, 9, 0))

    def test_fitbit_folder_passed_with_workout_file_keeps_the_file(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        zipfile.ZipFile(fx("fitbit-takeout.zip")).extractall(tmp)
        d, _ = K.load([os.path.join(tmp, "Takeout", "Fitbit", "Global Export Data"), fx("real-edge-820-bike.fit")])
        self.assertEqual(sum(w.source == "Workout files" for w in d.workouts), 1)
        self.assertEqual(sum(w.source == "Fitbit" for w in d.workouts), 2)

    def test_weight_unit_from_bmi(self):
        import src_fitbit
        self.assertAlmostEqual(src_fitbit._weight_kg(159.8, 23.7, 175)[0], 72.48, 1)   # pounds
        self.assertEqual(src_fitbit._weight_kg(72.5, 23.7, 175)[0], 72.5)              # kilograms


class TestSamsung(unittest.TestCase):
    def setUp(self):
        self.d = load("samsung")

    def test_combined_steps_not_device_rows(self):
        self.assertEqual(day(self.d, "Samsung Health", D(2025, 5, 1))["steps"], 8000)
        self.assertEqual(day(self.d, "Samsung Health", D(2025, 5, 2))["steps"], 12000)

    def test_exercise_local_time_type_route(self):
        w = self.d.workouts[0]
        self.assertEqual((w.start, w.type, w.name), (dt.datetime(2025, 5, 1, 7, 0), "Running", "Morning run"))
        self.assertEqual(w.route.point_count(), 12)
        self.assertEqual(self.d.workouts[1].type, "Other workout")

    def test_sleep_stages_and_zero_score(self):
        main = [s for s in self.d.sleeps if not s.nap][0]
        self.assertEqual((main.deep_min, main.light_min, main.rem_min, main.awake_min), (90, 270, 90, 30))
        self.assertEqual(main.asleep_min, 450)
        nap = [s for s in self.d.sleeps if s.nap][0]
        self.assertIsNone(nap.score)
        self.assertIsNone(nap.efficiency)

    def test_weight(self):
        b = self.d.body[0]
        self.assertEqual((b.weight_kg, b.body_fat_pct, b.bmi), (75.3, 18.2, 23.2))


class TestGoogleFit(unittest.TestCase):
    def test_daily_sessions_and_tcx_merge(self):
        d = load("googlefit-takeout.zip")
        self.assertEqual(day(d, "Google Fit", D(2024, 3, 31))["steps"], 9100)
        runs = [w for w in d.workouts if w.type == "Running"]
        self.assertEqual(len(runs), 1)                          # session + TCX are one workout
        r = runs[0]
        self.assertEqual(r.start, dt.datetime(2024, 3, 31, 6, 59))   # +05:30 from the file name
        self.assertEqual(r.distance_m, 5980.5)
        self.assertIsNotNone(r.route)
        self.assertEqual(r.max_hr, 151)
        self.assertEqual(d.body[0].weight_kg, 68.4)

    def test_tcx_with_several_activity_parts_is_added_up(self):
        d = load("googlefit-takeout.zip")
        w = [w for w in d.workouts if w.type == "Walking"][0]
        self.assertEqual((w.duration_s, w.distance_m), (1020, 1300))
        self.assertEqual(w.start, dt.datetime(2024, 4, 2, 18, 0))


class TestGarmin(unittest.TestCase):
    def setUp(self):
        self.d = load("garmin-export.zip")

    def test_units_cm_ms_kj(self):
        t = [w for w in self.d.workouts if w.type == "Treadmill running"][0]
        self.assertEqual((t.distance_m, t.duration_s, round(t.calories)), (5000, 1800, 350))
        self.assertEqual(t.start, dt.datetime(2024, 2, 1, 6, 0))

    def test_fit_in_nested_zip_matched(self):
        r = [w for w in self.d.workouts if w.type == "Road cycling"][0]
        self.assertIsNotNone(r.route)
        self.assertEqual(r.file, "test@example.com_7777.fit")

    def test_fit_without_gps_kept_golf_skipped(self):
        s = [w for w in self.d.workouts if w.type == "Strength training"]
        self.assertEqual(len(s), 1)
        self.assertEqual((s[0].calories, s[0].max_hr, s[0].duration_s), (310, 161, 2700))
        self.assertEqual(len(self.d.workouts), 3)

    def test_numbered_activity_files_without_parent_folder(self):
        d = load("garmin-numbered.zip")
        self.assertEqual(sorted(w.type for w in d.workouts), ["Road cycling", "Treadmill running"])

    def test_daily_distance_is_steps_distance_and_fuller_copy_wins(self):
        v = day(self.d, "Garmin", D(2024, 2, 1))
        self.assertEqual((v["steps"], v["distance_m"]), (9000, 7000))

    def test_daily_and_sleep_offset(self):
        v = day(self.d, "Garmin", D(2024, 2, 1))
        self.assertEqual((v["steps"], v["resting_hr"], v["active_min"], v["stress"], v["body_battery_max"]),
                         (9000, 52, 35, 31, 88))
        s = self.d.sleeps[0]
        self.assertEqual(s.start, dt.datetime(2024, 1, 31, 22, 30))   # GMT - 7 h from the daily summary
        self.assertEqual((s.asleep_min, s.score), (460, 81))


class TestApple(unittest.TestCase):
    def setUp(self):
        self.d = load("apple-health-export.zip")

    def test_two_devices_not_added(self):
        v = day(self.d, "Apple Health", D(2025, 5, 2))
        self.assertEqual(v["steps"], 7500)
        self.assertAlmostEqual(v["distance_m"], 3.75 * K.M_PER_MI, 1)
        self.assertAlmostEqual(v["calories_active"], 500, 1)     # kJ converted
        self.assertEqual(v["spo2_pct"], 97)
        self.assertTrue(any("more than one device" in n for n in self.d.sources["Apple Health"]["notes"]))

    def test_sleep_best_source_and_stages(self):
        self.assertEqual(len(self.d.sleeps), 1)
        s = self.d.sleeps[0]
        self.assertEqual((s.asleep_min, s.deep_min, s.light_min, s.rem_min), (440, 60, 280, 100))

    def test_workout_stats_and_route(self):
        r = self.d.workouts[0]
        self.assertEqual((r.type, r.avg_hr, r.max_hr), ("Running", 148, 171))
        self.assertAlmostEqual(r.distance_m, 3.1 * K.M_PER_MI, 1)
        self.assertIsNotNone(r.route)
        self.assertEqual(self.d.workouts[1].type, "Strength training")

    def test_routes_without_file_reference_match_by_start_time(self):
        d = load("apple-health-export-old.zip")
        run_ = [w for w in d.workouts if w.type == "Running"][0]
        self.assertIsNotNone(run_.route)
        self.assertEqual(run_.file, "route_2025-05-02_8.51am.gpx")
        self.assertTrue(any("matched no workout" in n for n in d.sources["Apple Health"]["notes"]))

    def test_routes_folder_alone_reads_as_workout_files(self):
        d = load("apple-routes-only.zip", tz="America/Denver")
        self.assertEqual(len(d.workouts), 1)
        self.assertEqual(d.workouts[0].start.replace(second=0, microsecond=0), dt.datetime(2025, 5, 2, 9, 51))

    def test_weight_pounds(self):
        b = self.d.body[0]
        self.assertAlmostEqual(b.weight_kg, 74.84, 2)
        self.assertAlmostEqual(b.body_fat_pct, 19.5, 3)


class TestOthers(unittest.TestCase):
    def test_oura(self):
        d = load("oura")
        v = day(d, "Oura", D(2025, 9, 14))
        self.assertEqual((v["steps"], v["readiness"], v["spo2_pct"], v["resting_hr"]), (8123, 77, 96.4, 50))
        self.assertNotIn("distance_m", v)      # 'equivalent walking distance' is not a real distance
        main = [s for s in d.sleeps if not s.nap][0]
        self.assertEqual((main.asleep_min, main.score), (440, 84))
        self.assertEqual(d.workouts[0].type, "Strength training")

    def test_whoop(self):
        d = load("whoop")
        v = day(d, "WHOOP", D(2025, 8, 9))
        self.assertEqual((v["readiness"], v["strain"], v["hrv_ms"]), (67, 14.2, 68.4))
        self.assertEqual(d.workouts[0].distance_m, 6000)

    def test_strava_fit_gz_and_utc(self):
        d = load("strava-export.zip")
        r = d.workouts[0]
        self.assertEqual((r.start, r.type), (dt.datetime(2017, 8, 21, 8, 18), "Ride"))
        self.assertIsNotNone(r.route)
        self.assertEqual(d.workouts[1].distance_m, 5012)       # the meters column, not km
        d2 = load("strava-export.zip", tz="America/New_York")
        self.assertEqual(d2.workouts[0].start, dt.datetime(2017, 8, 21, 4, 18))

    def test_loose_fit_files(self):
        d = load("real-edge-820-bike.fit", "indoor-strength.fit")
        self.assertEqual([w.type for w in d.workouts], ["Cycling", "Strength training"])
        self.assertAlmostEqual(d.workouts[0].distance_m, 457.12, 2)

    def test_two_sources_kept_apart_and_flagged(self):
        d = load("strava-export.zip", "real-elemnt-bolt.fit")
        self.assertEqual(len(d.workouts), 3)          # kept, but the second copy is flagged
        loose = [w for w in d.workouts if w.source == "Workout files"][0]
        self.assertTrue(any(n.startswith("same workout as Strava") for n in loose.notes), loose.notes)
        d = load("garmin-export.zip", "strava-export.zip")
        self.assertEqual(len(d.workouts), 5)

    def test_same_export_twice_is_deduplicated(self):
        d = load("whoop", "whoop")
        self.assertEqual(len(d.workouts), 1)

    def test_not_an_export(self):
        with self.assertRaises(K.FitError):
            load("not-an-export.txt")


class TestCleanups(unittest.TestCase):
    def test_exact_duplicates_counted_once_with_a_note(self):
        d = K.Data()
        d.source("Oura")
        for _ in range(2):
            d.workouts.append(K.Workout("Oura", dt.datetime(2025, 1, 1, 8), type="Walking", duration_s=600))
        d.finish()
        self.assertEqual(len(d.workouts), 1)
        self.assertTrue(any("listed twice" in n for n in d.sources["Oura"]["notes"]))

    def test_a_few_gps_fixes_are_not_a_route(self):
        import tracks
        d = K.Data()
        d.workouts.append(K.Workout("X", dt.datetime(2025, 1, 1), type="Weight lifting",
                                    route=tracks.route_from_points([(12.9, 77.6, None, None)] * 3)))
        d.finish()
        self.assertIsNone(d.workouts[0].route)

    def test_garmin_type_names(self):
        import src_garmin
        self.assertEqual(src_garmin._nice_type("biketoruntransition_v2"), "Bike to run transition")
        self.assertEqual(src_garmin._nice_type("cross_country_skiing_ws"), "Cross country skiing")

    def test_broken_pipe_is_quiet(self):
        p = subprocess.run(f"{sys.executable} {os.path.join(SCRIPTS, 'summary.py')} {fx('samsung')} --by day | head -1",
                           shell=True, capture_output=True, text=True)
        self.assertNotIn("Traceback", p.stderr)


class TestScripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_only_xlsx_is_a_full_workbook(self):
        out = os.path.join(self.tmp, "x")
        code, _, err = run("export.py", fx("garmin-export.zip"), "-o", out, "--only", "xlsx")
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(out), ["fitness-data.xlsx"])
        wb = zipfile.ZipFile(os.path.join(out, "fitness-data.xlsx")).read("xl/workbook.xml").decode()
        for tab in ("By month", "Daily", "Workouts", "About"):
            self.assertIn(f'name="{tab}"', wb)

    def test_info_markdown_and_json(self):
        code, out, err = run("info.py", fx("garmin-export.zip"), fx("samsung"))
        self.assertEqual(code, 0, err)
        self.assertIn("| Garmin |", out)
        self.assertIn("| Samsung Health |", out)
        code, out, _ = run("info.py", fx("garmin-export.zip"), "--json")
        j = json.loads(out)
        self.assertEqual(j["totals"]["workouts"], 3)

    def test_summary_by_month_imperial(self):
        code, out, err = run("summary.py", fx("fitbit-archive"), "--by", "month", "--units", "imperial", "--json")
        self.assertEqual(code, 0, err)
        j = json.loads(out)
        row = j["rows"][0]
        self.assertEqual((row["period"], row["steps_total"]), ("2021-06", 9010))
        self.assertAlmostEqual(row["workout_distance"], 10.0, 1)     # miles

    def test_export_all_files(self):
        out = os.path.join(self.tmp, "out")
        code, so, err = run("export.py", fx("apple-health-export.zip"), fx("oura"), "-o", out)
        self.assertEqual(code, 0, err)
        for f in ("daily.csv", "workouts.csv", "sleep.csv", "body.csv", "summary_by_month.csv", "fitness-data.xlsx",
                  "report.md", "routes/2025-05-02_0851_running.gpx"):
            self.assertTrue(os.path.exists(os.path.join(out, f)), f)
        with zipfile.ZipFile(os.path.join(out, "fitness-data.xlsx")) as z:
            names = z.namelist()
            self.assertIn("xl/worksheets/sheet6.xml", names)
            self.assertIn("Workouts", z.read("xl/workbook.xml").decode())
        with open(os.path.join(out, "daily.csv"), encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({r["Source"] for r in rows}, {"Apple Health", "Oura"})
        gpx = text(os.path.join(out, "routes/2025-05-02_0851_running.gpx"))
        self.assertIn("<type>Running</type>", gpx)

    def test_overwrite_reports_routes_from_an_earlier_run(self):
        out = os.path.join(self.tmp, "r")
        self.assertEqual(run("export.py", fx("strava-export.zip"), "-o", out)[0], 0)
        code, stdout, err = run("export.py", fx("garmin-export.zip"), "-o", out, "--overwrite")
        self.assertEqual(code, 0, err)
        self.assertIn("older file(s) in routes/ are not from this run", stdout)
        self.assertIn("older file(s) in routes/", text(os.path.join(out, "report.md")))

    def test_export_refuses_overwrite(self):
        out = os.path.join(self.tmp, "o")
        self.assertEqual(run("export.py", fx("whoop"), "-o", out)[0], 0)
        code, _, err = run("export.py", fx("whoop"), "-o", out)
        self.assertEqual(code, 1)
        self.assertIn("--overwrite", err)
        self.assertEqual(run("export.py", fx("whoop"), "-o", out, "--overwrite")[0], 0)

    def test_export_only_routes_and_dates(self):
        out = os.path.join(self.tmp, "r")
        code, _, err = run("export.py", fx("garmin-export.zip"), "-o", out, "--only", "routes", "--from", "2017-01-01",
                           "--until", "2017-12-31")
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(out)), ["routes"])
        self.assertEqual(len(os.listdir(os.path.join(out, "routes"))), 1)

    def test_errors(self):
        self.assertEqual(run("info.py", fx("not-an-export.txt"))[0], 1)
        self.assertEqual(run("info.py", fx("whoop"), "--from", "2025-13-01")[0], 1)
        self.assertEqual(run("info.py", fx("whoop"), "--tz", "Mars/Base")[0], 1)
        self.assertEqual(run("export.py", fx("whoop"), "--only", "pdf")[0], 1)
        self.assertEqual(run("export.py")[0], 2)
        code, out, _ = run("info.py", "/nope.zip", "--json")
        self.assertEqual(code, 1)
        self.assertIn("error", json.loads(out))

    def test_help(self):
        for s in ("info.py", "summary.py", "export.py"):
            code, out, _ = run(s, "--help")
            self.assertEqual(code, 0)
            self.assertIn("--units", out)

    def test_csv_formula_text_neutralized(self):
        d = tempfile.mkdtemp(dir=self.tmp)
        with open(os.path.join(d, "workouts.csv"), "w") as f:
            f.write("Cycle start time,Cycle end time,Cycle timezone,Workout start time,Workout end time,Duration (min),"
                    "Activity name\n2025-01-01 00:00:00,2025-01-02 00:00:00,UTC,2025-01-01 10:00:00,"
                    "2025-01-01 10:30:00,30,=HYPERLINK(\"x\")\n")
        out = os.path.join(self.tmp, "f")
        self.assertEqual(run("export.py", d, "-o", out, "--only", "workouts")[0], 0)
        self.assertIn("'=HYPERLINK", text(os.path.join(out, "workouts.csv")))


class TestSkillFiles(unittest.TestCase):
    def test_frontmatter(self):
        body = text(os.path.join(SKILL, "SKILL.md"))
        m = re.match(r"---\n(.*?)\n---\n", body, re.S)
        self.assertTrue(m)
        fm = m.group(1)
        self.assertIn("name: fitness-data-exporter", fm)
        desc = re.search(r'description: "(.*)"', fm).group(1)
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")

    def test_versions_match(self):
        plugin = json.loads(text(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        market = json.loads(text(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        skill = text(os.path.join(SKILL, "SKILL.md"))
        self.assertEqual(plugin["version"], market["plugins"][0]["version"])
        self.assertIn(f'version: "{plugin["version"]}"', skill)
        self.assertEqual(K.VERSION, plugin["version"])

    def test_readme_footer(self):
        lines = text(os.path.join(ROOT, "README.md")).rstrip("\n").split("\n")
        self.assertEqual(lines[-1], "<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
                                    "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")


if __name__ == "__main__":
    unittest.main()
