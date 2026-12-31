# Sample exports

Made-up data exports you can try the skill or the hosted MCP server with, so you don't have to share your own health data. Each one covers 90 days (September to November 2026) for an invented person, "Sample Runner", in the same layout, file names and units as the app's real export. No real person's data is here.

| File | What it is | Download |
|---|---|---|
| `apple-health-sample.zip` | Apple Health "Export All Health Data" zip: steps, distance, resting heart rate, sleep stages, weight, 58 workouts, 46 GPS routes | [apple-health-sample.zip](https://raw.githubusercontent.com/LorchZachery/fitness-data-exporter/main/samples/apple-health-sample.zip) |
| `strava-sample.zip` | Strava account archive: `activities.csv` plus 46 GPX activity files | [strava-sample.zip](https://raw.githubusercontent.com/LorchZachery/fitness-data-exporter/main/samples/strava-sample.zip) |
| `fitbit-sample.zip` | Fitbit data from Google Takeout: steps, distance, resting heart rate, HRV, sleep and sleep score, weight, 58 exercises | [fitbit-sample.zip](https://raw.githubusercontent.com/LorchZachery/fitness-data-exporter/main/samples/fitbit-sample.zip) |

Try them in ChatGPT or Claude with the MCP server (`https://fitness-mcp.lorchlabs.com/mcp`): attach a file and ask "What's in my Apple Health export?", "Summarize my Strava workouts by month" or "Export my Fitbit data to Excel".

`make_samples.py` rebuilds all three files (`python3 samples/make_samples.py`).
