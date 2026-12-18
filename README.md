# Fitness Data Exporter: Fitbit, Samsung Health, Google Fit, Garmin and Apple Health Exports to CSV, Excel and GPX

An open-source **AI agent skill** that opens the data export of your fitness tracker or health app and turns it into files you can use. Give your AI assistant the zip you downloaded and ask in plain words: export my Fitbit data to Excel, back up my Samsung Health before I switch phones, save my Google Fit history, turn my Garmin runs into GPX for Strava, how many steps did I average each month in 2024.

These exports are hundreds of JSON and CSV files with a different layout for every app, minute-by-minute data in UTC, steps counted twice by phone and watch, and units like Garmin's centimeters and kilojoules. A chat assistant that reads them by hand drops days, double counts steps and gets the dates wrong. This skill gives it **tested Python scripts** that read each export the way the app wrote it, report exactly what they found, and write clean CSV, Excel and GPX files.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies, and work offline. Not affiliated with Fitbit, Google, Samsung, Garmin, Apple, Oura, WHOOP or Strava; their names only say which exports it reads.

**Guide and FAQ:** [lorchlabs.com/skills/fitness-data-exporter](https://lorchlabs.com/skills/fitness-data-exporter)

## What it reads

| App | Export | What comes out |
|---|---|---|
| Fitbit | Google Takeout `Takeout/Fitbit` (2025 layout included) or the older fitbit.com archive | daily steps, distance, floors, active minutes, calories, resting HR, HRV, SpO2, sleep with stages and score, exercises, weight |
| Samsung Health | Settings > Download personal data folder | daily steps (combined devices), exercises with GPS routes, sleep with stages, weight and body composition |
| Google Fit | Google Takeout `Takeout/Fit` | daily metrics, sessions, TCX workouts with GPS, weight |
| Garmin Connect | Account > Data Management > Export your data | every activity, original FIT files as GPS routes, daily summaries (steps, resting HR, stress, body battery), sleep |
| Apple Health | Export All Health Data (`export.zip` / `export.xml`) | daily activity without iPhone + Watch double counting, workouts with routes, sleep stages, weight |
| Oura | Membership hub data export | daily activity, readiness, sleep periods, workouts, SpO2 |
| WHOOP | App data export | recovery, strain, HRV, sleep, workouts |
| Strava | Account archive | every activity, with the original FIT/GPX/TCX as GPX |
| Any watch | FIT, TCX, GPX files (Coros, Polar, Suunto, Wahoo, Zwift...) | one workout per file |

## Questions it answers

### How do I export my Fitbit data to CSV or Excel?
Download it from Google Takeout (tick only Fitbit), then `export.py takeout.zip --output fitness-export`. You get `daily.csv`, `workouts.csv`, `sleep.csv`, `body.csv` and `fitness-data.xlsx` with a tab for each. Fitbit's minute files are in UTC; the script moves them to your time zone from the export's profile, and uses the newer Takeout CSVs instead of the older JSON copies so nothing is counted twice.

### How do I export Samsung Health data to Excel?
Samsung Health > Settings > Download personal data. Pass the whole `samsunghealth_...` folder. Steps use Samsung's combined phone-and-watch total, exercise type codes become names (1002 = Running), and routes in `jsons/` become GPX files. Open `fitness-data.xlsx` in Excel for a tab each of daily totals, workouts, sleep and body measurements.

### How do I save my Google Fit data before it shuts down?
Google Takeout > Fit. `export.py` turns Daily activity metrics, All Sessions and the TCX workouts into one spreadsheet and GPX routes, with each workout at its local start time.

### How do I export Garmin data, or move workouts to Strava?
Request Garmin's data export, then `export.py garmin.zip --only routes,workouts`. Activities get real units (Garmin stores centimeters, milliseconds and kilojoules), and the original FIT files inside the export become GPX files you can upload to Strava, Komoot or another app.

### How do I export Apple Health data to CSV?
Health app > your picture > Export All Health Data. `export.py export.zip` streams even multi-gigabyte `export.xml` files, takes the higher of iPhone and Apple Watch steps for each day instead of adding them, and writes workouts with GPX routes, sleep stages and weight.

### Can I combine Fitbit and Garmin (or any two apps) in one spreadsheet?
Yes, pass both. Every row keeps its Source, they are never added together, and a workout both recorded gets a "same workout as ..." note.

A **Fitbit data exporter**, **Samsung Health export viewer**, **Google Fit Takeout converter**, **Garmin export to CSV** and **Apple Health export to Excel** tool your AI assistant runs on your own files, with nothing uploaded to a website.

## Example output

`export.py garmin.zip export.zip --output fitness-export` (on this repo's test exports):

```text
**Done:** wrote 7 output(s) to `fitness-export`

| File | Rows / files |
|---|---|
| daily.csv | 2 |
| workouts.csv | 5 |
| sleep.csv | 2 |
| body.csv | 1 |
| summary_by_month.csv | 4 |
| fitness-data.xlsx | 6 |
| routes/ | 2 |

| Source | Export | Dates | Days | Workouts | GPS routes | Sleeps | Weigh-ins |
|---|---|---|---|---|---|---|---|
| Garmin | Garmin Connect data export | 2017-06-12 to 2024-03-05 | 1 | 3 | 1 | 1 | 0 |
| Apple Health | Export All Health Data | 2025-05-02 to 2025-05-03 | 1 | 2 | 1 | 1 | 1 |
```

## Install

### Claude Code

```text
/plugin marketplace add LorchZachery/fitness-data-exporter
/plugin install fitness-data-exporter@fitness-data-exporter
```

### Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```bash
npx skills add LorchZachery/fitness-data-exporter
```

This uses the open-source [`skills`](https://github.com/vercel-labs/skills) installer (needs Node.js) and asks which agents to install for.

### Claude.ai and the Claude desktop app

1. Download `fitness-data-exporter.zip` from this repo's [Releases](https://github.com/LorchZachery/fitness-data-exporter/releases) page.
2. In Claude, open **Customize > Skills** (on some plans and versions this is under **Settings**), choose **Add**, then **Upload skill**, and select the zip.
3. Turn the skill on. Skills need code execution enabled; on Team and Enterprise plans an admin may need to allow uploads.

### ChatGPT

1. Download `fitness-data-exporter.zip` from [Releases](https://github.com/LorchZachery/fitness-data-exporter/releases).
2. In ChatGPT, open **Skills** (at the time of writing: **Plugins** in the sidebar, then the **Skills** tab), choose **Add**, then **Upload from your computer**.
3. Skills in ChatGPT are currently available on Business, Enterprise, Healthcare and Edu workspaces, and a workspace admin may need to enable skill uploads. Menu names change; check OpenAI's help center if yours differ.

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://fitness-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http fitness-data-exporter https://fitness-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add fitness-data-exporter --url https://fitness-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual install

Copy the `skills/fitness-data-exporter` folder into your agent's skills folder (for example `~/.claude/skills/` for Claude Code).

## How to use it

Attach or point to your export and just ask, for example:

- "What's in this Fitbit Takeout?"
- "Export my Samsung Health data to Excel."
- "Turn all my Garmin runs from 2025 into GPX files."
- "Average steps and sleep per month for the last two years, in miles."
- "I'm moving from Fitbit to Garmin. Put both histories in one spreadsheet."
- "Save my Google Fit data before it shuts down."

## The scripts

All in `skills/fitness-data-exporter/scripts/`, Python 3.9+ standard library only, each with `--help`, a markdown report by default and `--json`:

| Script | What it does |
|---|---|
| `info.py` | Which apps the input is from, dates, days, workouts, GPS routes, sleeps, weigh-ins, workout types, problems found, next steps |
| `summary.py` | Totals and averages by year, month, week or day per source, highlights, workouts by type |
| `export.py` | daily, workouts, sleep, body and monthly CSVs, one Excel workbook, GPX routes and a report; filter by dates and source |

The GPX, TCX and FIT reader is shared with the [GPX file fixer](https://github.com/LorchZachery/gpx-file-fixer) skill. Every script writes new files and never changes its input. Run the tests with `python3 -m unittest discover -s tests`; `tests/make_fixtures.py` builds a test export for every app.

## FAQ

**Does it upload my health data anywhere?**
No. The scripts run on your computer (or in your AI tool's sandbox) and make no network requests.

**Why are my daily steps different from the app by a few hundred?**
Apps count the day in your local time zone; some exports store minute data in UTC. The scripts move it to the export's time zone (Fitbit) or the one you give with `--tz`. If a day still differs, the app may have merged another device's steps that the export lists separately.

**Where are my Fitbit GPS routes?**
Fitbit's bulk export doesn't include them. Download each GPS exercise as TCX from the Fitbit website and pass the TCX files with the Takeout.

**Can it import my data into another app?**
Workouts with GPS become standard GPX files that Strava, Garmin Connect and Komoot accept. Daily steps and sleep can't be uploaded to most apps, but the spreadsheet keeps your full history.

**Is this medical advice?**
No. It reorganizes what your devices recorded.

## License

[MIT](LICENSE)

More free skills from Lorch Labs: [GPX file fixer](https://github.com/LorchZachery/gpx-file-fixer) · [Wrapped for any app](https://github.com/LorchZachery/wrapped-anything) · [Google Timeline exporter](https://github.com/LorchZachery/google-timeline-exporter) · [Photo date fixer](https://github.com/LorchZachery/photo-date-fixer) · [Printable topo map](https://github.com/LorchZachery/printable-topo-map) · [Backcountry trip planner](https://github.com/LorchZachery/backcountry-trip-planner)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
