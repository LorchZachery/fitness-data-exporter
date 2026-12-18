# Getting your data out of each app

Menus move often; these were checked in December 2026. Pass the downloaded `.zip` as is (or the unzipped folder) to the scripts.

| App | Where | What arrives | Pass this |
|---|---|---|---|
| Fitbit (Google account) | takeout.google.com > Deselect all > tick **Fitbit** > Next > Create export. Also from the Fitbit app: profile picture > Manage data and privacy | Email with a link, minutes to days. `takeout-*.zip` with `Takeout/Fitbit/` | the zip(s); a big export is split into several zips, pass them all |
| Fitbit (older fitbit.com archive) | fitbit.com > Settings > Data export > Request data (before the Google account move) | `MyFitbitData/<Name>/` with Physical Activity, Sleep, Personal & Account folders | the zip or folder |
| Samsung Health | Samsung Health app > Menu (three lines) > Settings > Download personal data > Download | A folder `samsunghealth_<name>_<date>` in the phone's Download folder (Internal storage > Download > Samsung Health) | the whole folder, including `jsons/` (routes) |
| Google Fit | takeout.google.com > Deselect all > tick **Fit** > Create export | `Takeout/Fit/` with Daily activity metrics, All Sessions, Activities (TCX) | the zip |
| Garmin Connect | garmin.com > sign in > Account > Data Management > Export your data > Request data export | Email link within 48 hours (often less). A zip with `DI_CONNECT/` | the zip (the UploadedFiles zips inside hold the FIT files with GPS) |
| Apple Health | iPhone Health app > your picture (top right) > Export All Health Data > Export, then share or save `export.zip` | `apple_health_export/export.xml` and `workout-routes/` | `export.zip`, or the folder |
| Oura | membership.ouraring.com (Membership hub) > Data export > Request export | Email link; a zip of semicolon-separated CSVs (dailyactivity, sleepmodel, ...) | the zip or folder; older single trends CSVs work too |
| WHOOP | WHOOP app > More > App Settings > Data Export > Create export | Email with a zip of physiological_cycles, sleeps, workouts CSVs | the zip |
| Strava | strava.com > Settings > My Account > Download or Delete Your Account > Get Started > Request your archive | Email link within a few hours. `activities.csv` and `activities/` (FIT, GPX, TCX) | the zip |
| Other watches (Coros, Polar, Suunto, Wahoo, Zwift, Amazfit) | Download each activity as FIT, TCX or GPX from the app or website | Workout files | the files, or a folder of them |

## Tips

- **Big exports**: Takeout splits large exports into 2 GB zips. Pass all parts in one command; files are matched across them.
- **Time zone**: Strava, loose FIT/GPX files and some Fitbit Takeouts store UTC. `info.py` says so; add `--tz America/Denver` (your zone) to get local days and start times.
- **Two apps**: pass both exports in one command to get one spreadsheet. Each row keeps its Source, and workouts recorded by both get a "same workout as ..." note.
- **Fitbit GPS routes**: Fitbit's bulk export doesn't include them. On fitbit.com (while it lasts), each GPS exercise has Export as TCX; pass those TCX files along with the Takeout.
- **Google Fit**: the Fit apps and APIs are being retired; download the Takeout while it is still offered.
