"""Shared library for the fitness-data-exporter scripts (not meant to be run directly).

Reads the data exports of fitness trackers and health apps (zip files, folders or loose files)
into one table model: days, workouts, sleep and body measurements. Each source module
(src_*.py) adds rows; this module holds the file access, time zones, units and outputs.
Python 3.9+ standard library only.
"""
import argparse
import collections
import csv
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
import zipfile

VERSION = "1.0.0"
MIN_ROUTE_M = 50           # GPS tracks shorter than this (stray fixes at the gym) are not routes
M_PER_MI = 1609.344
KG_PER_LB = 0.45359237
FT_PER_M = 3.28084
MAX_NESTED_ZIP = 1024 * 1024 * 1024   # nested zips bigger than this are skipped with a note
EXIT_INPUT = 1

csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))


class FitError(Exception):
    """A problem with an input or a request; the message is shown to the user."""


# ------------------------------------------------------------------ file access

class Entry:
    __slots__ = ("name", "size", "_open")

    def __init__(self, name, size, opener):
        self.name = name          # path shown to the user, '/'-separated
        self.size = size
        self._open = opener

    @property
    def base(self):
        return self.name.rsplit("/", 1)[-1]

    def open(self):
        return self._open()

    def read(self):
        with self.open() as f:
            data = f.read()
        if self.name.lower().endswith(".gz") or data[:2] == b"\x1f\x8b":
            try:
                data = gzip.decompress(data)
            except (OSError, EOFError) as e:
                raise FitError(f"{self.name}: damaged .gz file ({e})") from None
        return data

    def text(self):
        data = self.read()
        for enc in ("utf-8-sig", "utf-16"):
            try:
                if enc == "utf-16" and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                    continue
                return data.decode(enc)
            except UnicodeDecodeError:
                pass
        return data.decode("latin-1")

    def head(self, n=4096):
        with self.open() as f:
            data = f.read(n)
        if data[:2] == b"\x1f\x8b":
            try:
                with gzip.GzipFile(fileobj=self.open()) as g:
                    return g.read(n)
            except (OSError, EOFError):
                return b""
        return data

    def json(self):
        try:
            return json.loads(self.text())
        except ValueError as e:
            raise FitError(f"{self.name}: not valid JSON ({e})") from None

    def rows(self, skip=0, delimiter=None):
        """CSV rows as lists. delimiter=None sniffs ',' ';' or tab from the header."""
        lines = self.text().splitlines()[skip:]
        if not lines:
            return []
        if delimiter is None:
            h = lines[0]
            delimiter = max((",", ";", "\t"), key=lambda d: h.count(d))
        return list(csv.reader(lines, delimiter=delimiter))

    def dicts(self, skip=0, delimiter=None):
        """CSV rows as dicts. Repeated headers get ' #2', ' #3' (Strava repeats some)."""
        rows = self.rows(skip, delimiter)
        if not rows:
            return [], []
        head, seen = [], collections.Counter()
        for h in rows[0]:
            h = h.strip().lstrip("\ufeff")
            seen[h] += 1
            head.append(h if seen[h] == 1 else f"{h} #{seen[h]}")
        out = []
        for r in rows[1:]:
            if not any(c.strip() for c in r):
                continue
            out.append({h: (r[i] if i < len(r) else "") for i, h in enumerate(head)})
        return head, out


class Bundle:
    """Every file of the inputs (zip files, folders, loose files), with zips inside zips opened."""

    def __init__(self, paths):
        self.entries = []
        self.notes = []
        self._zips = []
        for p in paths:
            p = os.path.expanduser(p)
            if os.path.isdir(p):
                root = os.path.basename(os.path.normpath(p)) or p
                for d, dirs, files in os.walk(p):
                    dirs.sort()
                    for fn in sorted(files):
                        full = os.path.join(d, fn)
                        rel = root + "/" + os.path.relpath(full, p).replace(os.sep, "/")
                        self._add_file(full, rel)
            elif os.path.isfile(p):
                self._add_file(p, os.path.basename(p))
            else:
                raise FitError(f"not found: {p}")
        if not self.entries:
            raise FitError("no files found in the input")

    def _add_file(self, full, rel):
        if rel.lower().endswith(".zip"):
            try:
                z = zipfile.ZipFile(full)
            except (zipfile.BadZipFile, OSError) as e:
                self.notes.append(f"{rel}: not a readable zip file ({e}); skipped. If the download was cut "
                                  "off, download the export again.")
                return
            self._add_zip(z, rel)
            return
        size = os.path.getsize(full)
        self.entries.append(Entry(rel, size, lambda f=full: open(f, "rb")))

    def _add_zip(self, z, rel, depth=0):
        self._zips.append(z)
        for info in z.infolist():
            if info.is_dir() or info.filename.startswith("__MACOSX/") or info.filename.endswith(".DS_Store"):
                continue
            name = rel + "/" + info.filename
            if info.filename.lower().endswith(".zip") and depth < 2:
                if info.file_size > MAX_NESTED_ZIP:
                    self.notes.append(f"{name}: zip inside the zip is {info.file_size / 1e9:.1f} GB; skipped. "
                                      "Unzip it and pass the folder.")
                    continue
                try:
                    inner = zipfile.ZipFile(io.BytesIO(z.read(info)))
                except (zipfile.BadZipFile, OSError, RuntimeError) as e:
                    self.notes.append(f"{name}: unreadable zip inside the zip ({e}); skipped.")
                    continue
                self._add_zip(inner, name, depth + 1)
                continue
            self.entries.append(Entry(name, info.file_size, lambda z=z, i=info: z.open(i)))

    def find(self, pattern, flags=re.I):
        rx = re.compile(pattern, flags)
        return [e for e in self.entries if rx.search(e.name)]

    def close(self):
        for z in self._zips:
            try:
                z.close()
            except Exception:
                pass


# ------------------------------------------------------------------ values, dates, time zones

def num(v):
    """Float from text like '1,234.5', '1234', '' or None. None when not a number."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None
    s = str(v).strip().replace("\u00a0", "")
    if not s or s.lower() in ("null", "none", "nan", "--", "-"):
        return None
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"-?\d+,\d+", s):
        s = s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return None
    return f if f == f and abs(f) != float("inf") else None


_TZ_CACHE = {}


def get_tz(name):
    """tzinfo for an IANA name ('America/Denver'), 'UTC', or an offset like '+05:30' / 'UTC-0700'."""
    if not name:
        return None
    if name in _TZ_CACHE:
        return _TZ_CACHE[name]
    tz = None
    m = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])(\d{1,2}):?(\d{2})?", str(name).strip())
    if m:
        mins = int(m.group(2)) * 60 + int(m.group(3) or 0)
        tz = dt.timezone(dt.timedelta(minutes=mins if m.group(1) == "+" else -mins))
    elif str(name).upper() in ("UTC", "GMT", "Z"):
        tz = dt.timezone.utc
    else:
        try:
            import zoneinfo
            tz = zoneinfo.ZoneInfo(str(name))
        except Exception:
            tz = None
    _TZ_CACHE[name] = tz
    return tz


def parse_dt(s):
    """Parse ISO-ish date-times. Returns datetime (aware if the text has an offset) or None."""
    if s is None:
        return None
    if isinstance(s, dt.datetime):
        return s
    s = str(s).strip()
    if not s or s.lower() in ("null", "none"):
        return None
    s2 = s.replace("Z", "+00:00") if s.endswith("Z") else s
    s2 = re.sub(r" ([+-]\d{2})(\d{2})$", r"\1:\2", s2)          # '2024-01-01 08:00:00 -0700'
    s2 = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s2) if re.search(r"T.*[+-]\d{4}$", s2) else s2
    s2 = re.sub(r"(\.\d{6})\d+", r"\1", s2)                        # too many fraction digits
    m = re.match(r"^(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?)\.(\d{1,5})(?!\d)", s2)
    if m:
        s2 = s2[:m.end(1)] + "." + m.group(3).ljust(6, "0") + s2[m.end():]
    try:
        return dt.datetime.fromisoformat(s2)
    except ValueError:
        pass
    for fmt in ("%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%b %d, %Y, %I:%M:%S %p", "%b %d, %Y %I:%M:%S %p",
                "%d %b %Y, %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y/%m/%d %H:%M:%S", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def parse_date(s):
    if isinstance(s, dt.date) and not isinstance(s, dt.datetime):
        return s
    d = parse_dt(s)
    return d.date() if d else None


def local(t, tz=None):
    """Naive local wall time. Aware times convert to tz when given, else keep their own offset."""
    if t is None:
        return None
    if t.tzinfo is not None:
        if tz is not None:
            t = t.astimezone(tz)
        return t.replace(tzinfo=None)
    return t


def from_utc(t, tz):
    """Naive UTC time -> naive local time in tz (UTC when tz is None)."""
    if t is None:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return local(t, tz or dt.timezone.utc)


def from_ms(ms, tz=None):
    """Epoch milliseconds -> naive local time in tz (UTC wall time when tz is None)."""
    v = num(ms)
    if v is None:
        return None
    t = dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=v)
    return from_utc(t, tz) if tz else t


# ------------------------------------------------------------------ the data model

DAY_FIELDS = [
    # key, label, kind ('sum' adds rows of the same day and source, 'max' keeps the larger, 'avg' averages)
    ("steps", "Steps", "sum"),
    ("distance_m", "Distance", "sum"),
    ("floors", "Floors", "sum"),
    ("active_min", "Active minutes", "sum"),
    ("calories_total", "Calories burned", "sum"),
    ("calories_active", "Active calories", "sum"),
    ("resting_hr", "Resting heart rate", "avg"),
    ("hrv_ms", "HRV (ms)", "avg"),
    ("spo2_pct", "SpO2 %", "avg"),
    ("resp_rate", "Breathing rate", "avg"),
    ("stress", "Stress", "avg"),
    ("readiness", "Readiness / recovery score", "avg"),
    ("activity_score", "Activity score", "avg"),
    ("strain", "Strain", "avg"),
    ("body_battery_max", "Body battery high", "max"),
]
DAY_KIND = {k: kind for k, _, kind in DAY_FIELDS}


class Workout:
    __slots__ = ("source", "start", "end", "type", "name", "duration_s", "moving_s", "distance_m", "calories",
                 "avg_hr", "max_hr", "steps", "ascent_m", "route", "route_name", "id", "notes", "file")

    def __init__(self, source, start, **kw):
        self.source = source
        self.start = start
        for k in self.__slots__[2:]:
            setattr(self, k, kw.get(k))
        if self.notes is None:
            self.notes = []
        if self.end is None and start and self.duration_s:
            self.end = start + dt.timedelta(seconds=self.duration_s)
        if self.duration_s is None and start and self.end:
            self.duration_s = (self.end - start).total_seconds()


class Sleep:
    __slots__ = ("source", "night", "start", "end", "asleep_min", "in_bed_min", "deep_min", "light_min", "rem_min",
                 "awake_min", "efficiency", "score", "avg_hr", "lowest_hr", "hrv_ms", "nap", "id")

    def __init__(self, source, **kw):
        self.source = source
        for k in self.__slots__[1:]:
            setattr(self, k, kw.get(k))
        if self.night is None and self.end is not None:
            self.night = self.end.date()


class Body:
    __slots__ = ("source", "time", "weight_kg", "bmi", "body_fat_pct", "muscle_kg", "water_pct", "bone_kg")

    def __init__(self, source, time, **kw):
        self.source = source
        self.time = time
        for k in self.__slots__[2:]:
            setattr(self, k, kw.get(k))


class Data:
    def __init__(self):
        self.days = collections.OrderedDict()   # (source, date) -> {field: value}
        self._avg = collections.defaultdict(list)
        self.workouts = []
        self.sleeps = []
        self.body = []
        self.sources = collections.OrderedDict()  # label -> info dict
        self.notes = []

    def source(self, label, **info):
        s = self.sources.setdefault(label, {"label": label, "files": 0, "notes": []})
        s.update({k: v for k, v in info.items() if v is not None})
        return s

    def note(self, label, msg):
        s = self.source(label)
        if msg not in s["notes"]:
            s["notes"].append(msg)

    def day(self, label, date, **metrics):
        if date is None:
            return
        row = self.days.setdefault((label, date), {})
        for k, v in metrics.items():
            v = num(v)
            if v is None:
                continue
            kind = DAY_KIND[k]
            if kind == "sum":
                row[k] = row.get(k, 0) + v
            elif kind == "max":
                row[k] = max(row.get(k, v), v)
            else:
                self._avg[(label, date, k)].append(v)
                vals = self._avg[(label, date, k)]
                row[k] = sum(vals) / len(vals)

    def set_day(self, label, date, **metrics):
        """Set (replace) values: for sources that give one daily total per field."""
        if date is None:
            return
        row = self.days.setdefault((label, date), {})
        for k, v in metrics.items():
            v = num(v)
            if v is not None:
                row[k] = v

    def finish(self):
        """Sort, attach sleep minutes to days, flag workouts that two sources recorded."""
        seen, keep, dropped = set(), [], collections.Counter()
        for w in sorted(self.workouts, key=lambda w: (w.start or dt.datetime.min, w.source, w.route is None)):
            k = (w.source, w.start, w.type, round(w.duration_s or 0))
            if k in seen:            # the same export passed twice, or listed twice in the export
                dropped[w.source] += 1
                continue
            seen.add(k)
            if w.route is not None and _route_m(w.route) < MIN_ROUTE_M:
                w.route = None
            keep.append(w)
        self.workouts = keep
        for src, n in dropped.items():
            self.note(src, f"{n} workout(s) listed twice with the same start, type and duration were counted once.")
        self.sleeps.sort(key=lambda s: (s.start or dt.datetime.combine(s.night, dt.time()), s.source))
        self.body.sort(key=lambda b: (b.time, b.source))
        by_src = collections.defaultdict(list)
        for w in self.workouts:
            by_src[w.start.date() if w.start else None].append(w)
        for ws in by_src.values():
            for i, a in enumerate(ws):
                for b in ws[i + 1:]:
                    if a.source != b.source and a.start and b.start and abs((a.start - b.start).total_seconds()) <= 180:
                        b.notes.append(f"same workout as {a.source} ({fmt_time(a.start)})")
        self.days = collections.OrderedDict(sorted(self.days.items(), key=lambda kv: (kv[0][1], kv[0][0])))

    def filter(self, start=None, until=None, sources=None):
        def ok_date(d):
            return d is not None and (start is None or d >= start) and (until is None or d <= until)

        def ok_src(s):
            return not sources or any(x in s.lower() for x in sources)
        self.days = collections.OrderedDict((k, v) for k, v in self.days.items() if ok_date(k[1]) and ok_src(k[0]))
        self.workouts = [w for w in self.workouts if w.start and ok_date(w.start.date()) and ok_src(w.source)]
        self.sleeps = [s for s in self.sleeps if ok_date(s.night) and ok_src(s.source)]
        self.body = [b for b in self.body if ok_date(b.time.date()) and ok_src(b.source)]
        if sources:
            for k in list(self.sources):
                if not ok_src(k):
                    del self.sources[k]

    def counts(self, label=None):
        def mine(x):
            return label is None or x == label
        dates = [k[1] for k in self.days if mine(k[0])] + [w.start.date() for w in self.workouts if mine(w.source) and w.start] \
            + [s.night for s in self.sleeps if mine(s.source) and s.night] + [b.time.date() for b in self.body if mine(b.source)]
        return {
            "days": sum(1 for k in self.days if mine(k[0])),
            "workouts": sum(1 for w in self.workouts if mine(w.source)),
            "routes": sum(1 for w in self.workouts if mine(w.source) and w.route),
            "sleeps": sum(1 for s in self.sleeps if mine(s.source)),
            "body": sum(1 for b in self.body if mine(b.source)),
            "first": min(dates).isoformat() if dates else None,
            "last": max(dates).isoformat() if dates else None,
        }


# ------------------------------------------------------------------ loading


def _route_m(doc):
    import gpxkit
    try:
        return gpxkit.stats(doc).get("distance_m") or 0
    except Exception:
        return 0


def source_modules():
    import src_apple
    import src_files
    import src_fitbit
    import src_garmin
    import src_googlefit
    import src_oura
    import src_samsung
    import src_strava
    import src_whoop
    # order matters: loose workout files last (they skip files a source already used)
    return [src_fitbit, src_googlefit, src_samsung, src_garmin, src_apple, src_oura, src_whoop, src_strava, src_files]


def load(paths, tz=None, routes=True, heart_rate=False):
    """Read every input. Returns (Data, Bundle). tz is an IANA name or None (each export's own zone)."""
    bundle = Bundle(paths)
    data = Data()
    data.notes.extend(bundle.notes)
    opts = {"tz": get_tz(tz) if tz else None, "tz_name": tz, "routes": routes, "heart_rate": heart_rate,
            "used": set()}
    if tz and opts["tz"] is None:
        raise FitError(f"unknown time zone {tz!r}; use a name like America/Denver or Europe/Berlin")
    found = False
    try:
        for mod in source_modules():
            hit = mod.detect(bundle, opts)
            if not hit:
                continue
            found = True
            try:
                mod.read(bundle, data, opts, hit)
            except FitError as e:
                data.note(mod.LABEL, f"Could not read part of the export: {e}")
    finally:
        bundle.close()
    if not found:
        names = ", ".join(e.name for e in bundle.entries[:5])
        raise FitError("no fitness or health export recognized in the input (looked at: " + names
                       + (", ..." if len(bundle.entries) > 5 else "") + "). Supported: Fitbit / Google Takeout "
                       "Fitbit, Google Fit Takeout, Samsung Health, Garmin Connect, Apple Health, Oura, WHOOP, "
                       "Strava, and FIT / TCX / GPX workout files. See references/getting-your-data.md.")
    data.finish()
    return data, bundle


# ------------------------------------------------------------------ units and formatting

class Units:
    def __init__(self, system="metric"):
        self.imperial = system == "imperial"
        self.dist = "mi" if self.imperial else "km"
        self.weight = "lb" if self.imperial else "kg"
        self.height = "ft" if self.imperial else "m"

    def d(self, m, nd=2):
        if m is None:
            return None
        return round(m / (M_PER_MI if self.imperial else 1000.0), nd)

    def w(self, kg, nd=1):
        if kg is None:
            return None
        return round(kg / KG_PER_LB if self.imperial else kg, nd)

    def h(self, m, nd=0):
        if m is None:
            return None
        return round(m * FT_PER_M if self.imperial else m, nd)


def fmt_time(t):
    return t.strftime("%Y-%m-%d %H:%M") if t else ""


def fmt_dur(s):
    if s is None:
        return ""
    s = int(round(s))
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02d}:{s % 60:02d}" if h else f"{m}:{s % 60:02d}"


def fmt_int(v):
    return "" if v is None else f"{v:,.0f}"


def r1(v, nd=1):
    return None if v is None else round(v, nd)


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if c is None else str(c).replace("|", "/") for c in r) + " |")
    return "\n".join(out)


# ------------------------------------------------------------------ command line

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def parser(description, epilog=None):
    p = Parser(description=description, epilog=epilog, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="export .zip files, unzipped folders, or FIT/TCX/GPX files")
    p.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", help="first date to include")
    p.add_argument("--until", metavar="YYYY-MM-DD", help="last date to include")
    p.add_argument("--source", help="only these sources (comma list, e.g. fitbit,garmin)")
    p.add_argument("--tz", help="time zone for exports that store UTC times (e.g. America/Denver). "
                                "Default: the zone in the export's profile, else UTC")
    p.add_argument("--units", choices=["metric", "imperial"], default="metric",
                   help="km/kg (default) or mi/lb")
    p.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    return p


def dates(args):
    def d(s, name):
        if not s:
            return None
        v = parse_date(s)
        if v is None or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s.strip()):
            raise FitError(f"--{name} must be a date like 2025-01-31, not {s!r}")
        return v
    a, b = d(args.date_from, "from"), d(args.until, "until")
    if a and b and a > b:
        raise FitError("--from is after --until")
    return a, b


def run(main):
    """Call main(); turn FitError into a clean message and exit code 1."""
    as_json = "--json" in sys.argv
    try:
        return main()
    except BrokenPipeError:          # output piped into head and closed early
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0
    except FitError as e:
        if as_json:
            print(json.dumps({"error": str(e)}))
        else:
            print(f"Error: {e}", file=sys.stderr)
        return EXIT_INPUT
    except KeyboardInterrupt:
        return 130


def json_default(o):
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    raise TypeError(type(o).__name__)
