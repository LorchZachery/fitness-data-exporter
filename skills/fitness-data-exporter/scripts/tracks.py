"""Workout files (FIT, TCX, GPX, plain or .gz) -> a summary and a GPS route. Uses gpxkit."""
import datetime as dt
import gzip
import re
import xml.etree.ElementTree as ET

import gpxkit

FIT_SPORTS = {
    0: "Workout", 1: "Running", 2: "Cycling", 4: "Fitness equipment", 5: "Swimming", 6: "Basketball",
    7: "Soccer", 8: "Tennis", 9: "American football", 10: "Training", 11: "Walking", 12: "Cross-country skiing",
    13: "Alpine skiing", 14: "Snowboarding", 15: "Rowing", 16: "Mountaineering", 17: "Hiking", 18: "Multisport",
    19: "Paddling", 20: "Flying", 21: "E-biking", 22: "Motorcycling", 23: "Boating", 24: "Driving", 25: "Golf",
    26: "Hang gliding", 27: "Horseback riding", 28: "Hunting", 29: "Fishing", 30: "Inline skating",
    31: "Rock climbing", 32: "Sailing", 33: "Ice skating", 34: "Skydiving", 35: "Snowshoeing",
    36: "Snowmobiling", 37: "Stand-up paddleboarding", 38: "Surfing", 39: "Wakeboarding", 40: "Water skiing",
    41: "Kayaking", 42: "Rafting", 43: "Windsurfing", 44: "Kitesurfing", 47: "Boxing", 48: "Floor climbing",
    53: "Diving", 62: "HIIT", 64: "Racket sports",
}
FIT_SUB = {6: "Indoor cycling", 1: "Treadmill", 58: "Virtual ride", 17: "Lap swimming", 18: "Open water swimming",
           20: "Strength training", 3: "Trail running"}
EXTS = (".fit", ".tcx", ".gpx", ".fit.gz", ".tcx.gz", ".gpx.gz")


def is_track(name):
    return name.lower().endswith(EXTS)


def _utc(epoch):
    return dt.datetime(1970, 1, 1) + dt.timedelta(seconds=epoch) if epoch is not None else None


def read_track(name, data):
    """Return {'doc', 'start' (naive UTC), 'end', 'type', 'duration_s', 'moving_s', 'distance_m',
    'calories', 'avg_hr', 'max_hr', 'ascent_m', 'notes'}; doc is None without GPS points."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    fmt = gpxkit.detect_format(re.sub(r"\.gz$", "", name, flags=re.I), data)
    doc = gpxkit.Doc()
    doc.source_path = name
    out = {"doc": None, "notes": []}
    readers = {"gpx": gpxkit.read_gpx, "tcx": gpxkit.read_tcx, "fit": gpxkit.read_fit}
    if fmt not in readers:
        out["notes"].append(f"{name}: not a FIT, TCX or GPX file")
        return out
    try:
        readers[fmt](data, doc)
        doc.prune()
        if doc.point_count():
            out["doc"] = doc
    except (gpxkit.GpxError, ValueError, IndexError, KeyError, ET.ParseError) as e:
        if "no records with a GPS position" not in str(e):
            out["notes"].append(f"{name}: {e}")
    if fmt == "fit":
        _fit_summary(doc, out)
    elif fmt == "tcx":
        _tcx_summary(data, out)
    if out["doc"] is not None:
        s = gpxkit.stats(out["doc"])
        times = [p.time for p in out["doc"].all_points() if p.time is not None]
        if times and out.get("start") is None:
            out["start"] = _utc(min(times))
        if times and out.get("duration_s") is None:
            out["duration_s"] = max(times) - min(times)
        if out.get("distance_m") is None:
            out["distance_m"] = s.get("distance_m")
        if out.get("ascent_m") is None:
            out["ascent_m"] = s.get("gain_m")
        hrs = [_hr(p) for p in out["doc"].all_points()]
        hrs = [h for h in hrs if h]
        if hrs and out.get("avg_hr") is None:
            out["avg_hr"] = sum(hrs) / len(hrs)
            out["max_hr"] = max(hrs)
        if out.get("type") is None:
            out["type"] = _gpx_type(out["doc"])
    if out.get("start") and out.get("duration_s") and not out.get("end"):
        out["end"] = out["start"] + dt.timedelta(seconds=out["duration_s"])
    return out


def _hr(p):
    for x in p.ext or ():
        for el in x.iter():
            if el.tag.rsplit("}", 1)[-1] == "hr" and el.text:
                try:
                    return float(el.text)
                except ValueError:
                    return None
    return None


def _gpx_type(doc):
    for line in doc.lines:
        t = (line.fields or {}).get("type")
        if t:
            return t.replace("_", " ").title()
    return None


def _fit_summary(doc, out):
    ss = getattr(doc, "fit_session", None) or []
    if not ss:
        return
    s = ss[0]
    start = s.get(2) if s.get(2) is not None else s.get(253)
    if start is not None:
        out["start"] = _utc(start + gpxkit.FIT_EPOCH)
    sport = FIT_SUB.get(s.get(6)) or FIT_SPORTS.get(s.get(5))
    if s.get(5) is not None and not sport:
        sport = f"Sport {s.get(5)}"
    out["type"] = sport
    tot = lambda k, scale: sum((x.get(k) or 0) for x in ss) / scale if any(x.get(k) is not None for x in ss) else None
    out["duration_s"] = tot(7, 1000.0)
    out["moving_s"] = tot(8, 1000.0)
    out["distance_m"] = tot(9, 100.0)
    out["calories"] = tot(11, 1.0)
    out["ascent_m"] = tot(22, 1.0)
    out["avg_hr"] = s.get(16)
    out["max_hr"] = max((x.get(17) for x in ss if x.get(17)), default=None)


def _tcx_summary(data, out):
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return
    def loc(el):
        return el.tag.rsplit("}", 1)[-1]
    acts = [el for el in root.iter() if loc(el) == "Activity"]
    if not acts:
        return
    # one file can hold several <Activity> parts (Google Fit splits a walk at pauses): add them all up
    sport = next((a.get("Sport") for a in acts if a.get("Sport") and a.get("Sport").lower() != "other"), None)
    if sport:
        out["type"] = sport
    if len(acts) > 1:
        out["parts"] = len(acts)
    secs = dist = cal = 0.0
    maxhr, hrsum, hrw = None, 0.0, 0.0
    start = None
    laps = sorted((el for a in acts for el in a.iter() if loc(el) == "Lap"), key=lambda l: l.get("StartTime") or "")
    for lap in laps:
        start = start or lap.get("StartTime")
        vals = {loc(c): c for c in lap}
        def f(k):
            el = vals.get(k)
            if el is None:
                return None
            txt = el.text if el.text and el.text.strip() else "".join(x.text or "" for x in el)
            try:
                return float(txt)
            except (TypeError, ValueError):
                return None
        t = f("TotalTimeSeconds") or 0
        secs += t
        dist += f("DistanceMeters") or 0
        cal += f("Calories") or 0
        a_hr, m_hr = f("AverageHeartRateBpm"), f("MaximumHeartRateBpm")
        if a_hr:
            hrsum += a_hr * t
            hrw += t
        if m_hr:
            maxhr = max(maxhr or 0, m_hr)
    if start:
        try:
            t0 = dt.datetime.fromisoformat(start.replace("Z", "+00:00"))
            if t0.tzinfo:
                t0 = t0.astimezone(dt.timezone.utc).replace(tzinfo=None)
            out["start"] = t0
        except ValueError:
            pass
    if secs:
        out["duration_s"] = secs
    if dist:
        out["distance_m"] = dist
    if cal:
        out["calories"] = cal
    if hrw:
        out["avg_hr"] = hrsum / hrw
    if maxhr:
        out["max_hr"] = maxhr


def write_gpx(doc, path, name=None, wtype=None):
    d = doc.shell()
    d.lines = doc.lines
    if name:
        d.set_name(name)
    if wtype:
        for line in d.lines:
            line.fields = dict(line.fields or {})
            line.fields["type"] = wtype
            if name:
                line.fields["name"] = name
    with open(path, "w", encoding="utf-8") as f:
        f.write(gpxkit.to_gpx(d, precision=7, creator="fitness-data-exporter (Lorch Labs)"))


def route_from_points(points, name=None):
    """points: [(lat, lon, ele or None, naive UTC datetime or None)] -> gpxkit.Doc."""
    doc = gpxkit.Doc()
    seg = []
    for lat, lon, ele, t in points:
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        ts = (t - dt.datetime(1970, 1, 1)).total_seconds() if t else None
        seg.append(gpxkit.Point(lat, lon, ele, ts))
    if not seg:
        return None
    doc.lines.append(gpxkit.Line("trk", [seg], {"name": name} if name else {}))
    doc.source_format = "points"
    return doc
