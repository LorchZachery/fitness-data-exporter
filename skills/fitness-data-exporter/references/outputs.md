# What export.py writes

All files go to the `--output` folder (default `fitness-export`). Columns that are empty for every row are left out, so a WHOOP export has no Steps column. Units follow `--units` (metric: km, kg, m; imperial: mi, lb, ft). Dates and times are local wall time.

| File | One row per | Columns |
|---|---|---|
| `daily.csv` | day and source | Steps, Distance, Floors, Active minutes, Calories burned (total), Active calories, Resting heart rate, HRV (ms), SpO2 %, Breathing rate, Stress, Readiness / recovery, Activity score, Strain, Body battery high, Sleep (hours of the main sleep that ended that day), Sleep score |
| `workouts.csv` | workout | Start, End, Source, Type, Name, Duration (h:mm:ss) and minutes, Moving minutes, Distance, Pace (running and walking types), Avg speed, Calories, Avg and Max heart rate, Steps, Climb, Route file, Notes |
| `sleep.csv` | sleep (naps included) | Night (the date you woke up), Start, End, Asleep and In bed hours, Deep, Light (Apple "Core"), REM and Awake minutes, Efficiency %, Score, heart rate, HRV, Nap |
| `body.csv` | weigh-in | Weight, BMI, Body fat %, Muscle, Water % |
| `summary_by_month.csv` | month and source | Days with data, Steps per day, Steps, Distance, Active minutes per day, Resting HR, HRV, Sleep hours per night, Sleep score, Workouts, Workout hours and distance, First and last weight |
| `fitness-data.xlsx` | | Tabs: By month, Daily, Workouts, Sleep, Weight, About (sources, time zones, notes). Dates are real Excel dates; every tab has filters |
| `routes/*.gpx` | GPS workout | GPX 1.1 track named `YYYY-MM-DD_HHMM_type.gpx`, with time, elevation and heart rate where the source had them. Uploads to Strava, Garmin Connect, Komoot, Google Earth |
| `report.md` | | Sources, totals by year, highlights (most steps, longest workout, average sleep, weight change), workouts by type, notes |

## How sources are combined

- Rows never add two sources together. A day with Fitbit and Garmin data has two rows; filter or pivot on Source.
- Inside one source, duplicates are removed: Apple Health phone + watch steps take the higher device per day; Samsung uses its own combined-device total; the same export passed twice counts once.
- A workout two sources recorded within 3 minutes of each other gets a Notes entry "same workout as <source> (<time>)" on the second one.
- Sleep: `sleep.csv` lists every sleep. `daily.csv` and the summaries use the longest non-nap sleep of each night.

## Units read from each export

| Source | Raw unit in the file | Converted |
|---|---|---|
| Fitbit JSON distance | centimeters | meters |
| Fitbit weight JSON | the account's unit (kg or lb) | kg, decided from BMI and height |
| Garmin activities | distance cm, elevation cm, time ms, calories kJ | m, m, s, kcal |
| Garmin weight | grams | kg |
| Apple Health | whatever the record says (mi, km, lb, kJ, %, 0-1 fractions) | m, kg, kcal, percent |
| Samsung Health | meters, kilograms, milliseconds | unchanged / seconds |
| Strava activities.csv | first Distance column in display units, second in meters | meters (second column) |
