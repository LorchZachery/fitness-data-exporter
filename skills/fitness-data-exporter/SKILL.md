---
name: fitness-data-exporter
description: "Fitness and health data exporter that runs tested scripts on the real export files. Use it when someone downloaded their data from a fitness tracker or health app and wants to open, convert, back up or move it: export Fitbit data to CSV or Excel (Google Takeout Fitbit folder or the old fitbit.com archive), Samsung Health export (Download personal data folder), Google Fit Takeout before it shuts down, Garmin Connect data export, Apple Health export.zip or export.xml, Oura, WHOOP or Strava exports, or a pile of FIT, TCX and GPX workout files. Makes clean spreadsheets of daily steps, distance, calories, resting heart rate, HRV and sleep, every workout, every night of sleep and every weigh-in, one Excel workbook, GPX files of every GPS workout for Strava, Garmin Connect or Komoot, and a summary report with totals by year, month or week. Handles UTC minute data, phone plus watch steps without double counting, Garmin kilojoules and centimeters, pounds versus kilograms. Explains how to request each export."
license: MIT
compatibility: Python 3.9+ standard library. Works offline; no account, no upload, no API key.
metadata:
  author: Lorch Labs LLC
  version: "1.1.0"
---

# Fitness Data Exporter

Turn the data exports of fitness trackers and health apps into clean spreadsheets, GPX routes and a summary report with deterministic scripts. These exports are hundreds of files of nested JSON and CSV with mixed units and time zones: **never read them into the chat or total them by hand.** Run the scripts and report what they print.

## Ground rules (always)

- **Inspect first.** Run `info.py` on the input. It names each app it found, the dates, how many days, workouts, GPS routes, sleeps and weigh-ins, and lists problems.
- **Health data is private.** Work on the files locally. Don't paste heart rate, sleep, weight or GPS coordinates into the chat unless the user asked for them. The export folder also holds names, emails and birth dates in profile files: never repeat those. Outputs stay on the user's machine.
- **Never change the input.** Scripts only read it. `export.py` refuses to overwrite earlier outputs unless `--overwrite`.
- **Report every note** the scripts print (time zone used, steps from two devices, routes missing from the export, files that couldn't be read). Never summarize a warning away.
- **Not medical advice.** Numbers come from the user's devices; don't diagnose from them.

## Getting the files

If the user has no export yet, give the steps for their app from `references/getting-your-data.md` (Fitbit: Google Takeout > Fitbit; Samsung Health: Settings > Download personal data; Google Fit: Takeout > Fit; Garmin: account Data Management > Export your data; Apple Health: profile picture > Export All Health Data; Oura: Membership hub > Data export; WHOOP: App Settings > Data Export; Strava: Download or Delete Your Account > Request your archive). Exports can take from minutes to a few days to arrive.

## Running the scripts

Scripts are in `scripts/` next to this file and need only Python 3.9+. Every script has `--help`, prints a markdown report by default and JSON with `--json`. Exit code 0 is success; 1 is bad input (the message says why); 2 is a mistyped option. On Windows, use `py` (or `python`) if `python3` isn't found.

**The user didn't say where the file is?** Don't ask for a path. Run `info.py` with no file (or `find_files.py`, with a folder to look in another place): it lists the likely files in Downloads, Desktop and Documents, newest first, with the next command. Name the one you are about to use, so the user can say if it's the wrong one. It reads only file names and the names inside zips.

Inputs: the `.zip` exactly as downloaded (zips inside zips are opened), the unzipped folder, or files. Several inputs at once are fine, also from different apps; each keeps its own Source column and they are never added together. Common options: `--from YYYY-MM-DD`, `--until YYYY-MM-DD`, `--source fitbit,garmin`, `--units metric|imperial`, `--tz America/Denver` (for exports stored in UTC: Strava, loose FIT files, and Fitbit Takeouts with no time zone in the profile; info.py says when it's needed).

| The user says | Run |
|---|---|
| "What's in my Fitbit/Garmin/Samsung export?", "how many steps did I average in 2024?" | `info.py INPUT`, then `summary.py INPUT --by year` |
| "Export Fitbit to CSV / Excel", "back up my Samsung Health", "save my Google Fit data before it shuts down" | `export.py INPUT --output fitness-export` |
| "Move my runs to Strava / Garmin / Komoot", "Apple Health workouts to GPX" | `export.py INPUT --only routes,workouts` (GPX in `routes/`) |
| "Monthly totals", "weekly steps", "compare 2023 and 2024" | `summary.py INPUT --by month` (or `week`, `day`; add `--from/--until`) |
| "My sleep / resting heart rate / weight over time" | `export.py INPUT --only sleep,daily,body,xlsx` |
| "I'm switching from Fitbit to Garmin and want everything in one sheet" | `export.py fitbit.zip garmin.zip --output all-my-data` |

## Workflow

1. **Inspect**: `python3 scripts/info.py INPUT`. Read "Issues found" and "Suggested next steps".
2. **Ask only what changes the result**: which dates, km or miles, and their time zone if info.py says the export has UTC times.
3. **Run** `export.py` or `summary.py`.
4. **Report** in this shape:

```markdown
**Done:** <what was made, where>

| | Count |
|---|---|
| Days | ... |
| Workouts (with GPS) | ... |
| Nights of sleep | ... |
| Weigh-ins | ... |

- <each file made, one line each>
- <each note, in plain words>

Next: <one line: open fitness-data.xlsx, or upload the GPX files to the app they named>
```

5. Tell the user how to use what was made: Excel or Google Sheets (open `fitness-data.xlsx`: By month, Daily, Workouts, Sleep, Weight and About tabs), Strava (Upload activity > File, up to 25 GPX at a time), Garmin Connect (Import data), Komoot (Upload).

## Facts the scripts rely on

- **Fitbit Takeout:** minute files and, in Google Takeout, exercise start times are UTC (sleep times are already local); they move to the time zone in `Your Profile/Profile.csv`. The newer `Physical Activity_GoogleData` CSVs win over the older JSON files for the same metric (never both). JSON distances are centimeters. Fitbit exports have no GPS routes; the website's per-workout TCX download does.
- **Samsung Health:** daily steps come from the combined-devices row (source_type -2), not phone plus watch. Exercise types are numeric codes (1002 running, 11007 cycling, 0 other workout). Routes are in `jsons/`.
- **Garmin:** summarizedActivities distances and elevation are centimeters, durations milliseconds, calories kilojoules. Routes are the original FIT files inside `DI-Connect-Uploaded-Files/UploadedFiles_*.zip`, matched to activities by start time.
- **Apple Health:** when iPhone and Apple Watch both count steps, each day takes the higher device, not the sum. Units in the file (mi, lb, kJ) are converted.
- **Oura:** "equivalent walking distance" is an activity measure, not distance walked, so it is not shown as distance.
- Workouts that two sources recorded at the same time get a note ("same workout as Garmin"); they are not deleted.

Column meanings and units for every output: `references/outputs.md`. No code execution available? Explain what the scripts would do and point the user to the repository; don't try to total a fitness export by hand in the chat.

## References

- `references/getting-your-data.md`: how to request the export in each app, how long it takes, which file to pass.
- `references/outputs.md`: every output file and column, units, and how sources are combined.
