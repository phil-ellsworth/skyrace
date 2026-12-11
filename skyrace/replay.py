"""Build a self-contained replay file from a recorded race.

Input: a race config plus, per flight id, any of
  <id>.trace.json    an adsb.lol trace (readsb `trace_full_<hex>.json`, plain or gzipped), e.g. from
                     adsb.lol's daily globe_history archive; may hold the plane's other legs that day
  <id>.jsonl         fixes logged by the live server: {"t", "lat", "lon", "alt", "gs", ...}
Output: one JSON file with relative times, no callsigns or aircraft ids, and the
narrator's commentary precomputed, so the map can play it back with no network.
"""
import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .geo import distance_nm
from .narrator import Narrator, touched_down
from .recap import recap
from .tracks import FIELDS, position_at

STEP_S = 15
TAXI_KEEP_S = 8 * 60
FILL_GAP_S = 60
PARKED_GAP_S = 10 * 60
NEAR_NM = 30


def from_trace(doc):
    """readsb trace rows: [dt, lat, lon, alt_baro or "ground", gs, track, flags, baro_rate, ...,
    geom_alt (10), geom_rate (11), ...], times relative to doc["timestamp"]."""
    if isinstance(doc, (bytes, bytearray)):
        doc = json.loads(gzip.decompress(doc) if doc[:2] == b"\x1f\x8b" else doc)
    pts = []
    for row in doc.get("trace") or []:
        row = list(row) + [None] * (12 - len(row))
        dt, lat, lon, alt, gs, track, _flags, rate = row[:8]
        ground = alt == "ground"
        alt = 0 if ground else alt if alt is not None else row[10]
        if lat is None or lon is None or alt is None:
            continue
        pts.append({"t": doc["timestamp"] + dt, "lat": lat, "lon": lon, "alt": alt, "ground": ground,
                    "gs": gs, "track": track, "rate": rate if rate is not None else row[11]})
    return pts


def from_jsonl(lines):
    pts = []
    for line in lines:
        if line.strip():
            p = json.loads(line)
            if p.get("lat") is not None:
                pts.append({k: p.get(k) for k in FIELDS})
    return pts


def merge(trace, fixes):
    """The trace, plus logged fixes only where the trace has a gap of more than FILL_GAP_S.
    Every point is a recorded one; nothing is smoothed or made up."""
    trace = sorted(trace, key=lambda p: p["t"])
    if not trace:
        return sorted(fixes, key=lambda p: p["t"])
    times = [p["t"] for p in trace]

    def adds_detail(t):
        before = max((x for x in times if x <= t), default=None)
        after = min((x for x in times if x >= t), default=None)
        if before is None or after is None:
            return True
        return after - before > FILL_GAP_S and t - before > FILL_GAP_S / 2 and after - t > FILL_GAP_S / 2

    return sorted(trace + [p for p in fixes if adds_detail(p["t"])], key=lambda p: p["t"])


def leg(f, pts):
    """The one leg from f["from"] to f["to"], gate to gate: the ground run before its takeoff near
    the origin back to where the plane was parked, through to the taxi after touchdown."""
    near = lambda p, ap: distance_nm(p["lat"], p["lon"], ap["lat"], ap["lon"]) < NEAR_NM
    for i, p in enumerate(pts):
        takeoff = i == 0 or pts[i - 1]["ground"] or p["t"] - pts[i - 1]["t"] >= PARKED_GAP_S
        if p["ground"] or not takeoff or not near(p, f["from"]):
            continue
        j = i
        while j < len(pts) and not pts[j]["ground"] and not touched_down(f, pts[j]):
            j += 1
        if j == len(pts) or not near(pts[j], f["to"]):
            continue
        a = i
        while a > 0 and pts[a - 1]["ground"] and pts[a]["t"] - pts[a - 1]["t"] < PARKED_GAP_S:
            a -= 1
        b = j
        while b + 1 < len(pts) and (pts[b + 1]["ground"] or touched_down(f, pts[b + 1])) \
                and pts[b + 1]["t"] - pts[b]["t"] < PARKED_GAP_S:
            b += 1
        return pts[a:b + 1]
    return pts


def reports_ground(f, pts):
    """Whether the leg's own data says "ground" once the plane is down at the destination."""
    return any(p["ground"] and distance_nm(p["lat"], p["lon"], f["to"]["lat"], f["to"]["lon"]) < 4 for p in pts)


def trim(f, pts):
    """Drop the long tail of taxiing and any repeats; returns (points, off_t, landed_t)."""
    out, off, landed = [], None, None
    for p in pts:
        if out and p["t"] <= out[-1]["t"]:
            continue
        near_origin = distance_nm(p["lat"], p["lon"], f["from"]["lat"], f["from"]["lon"]) < 30
        if not p["ground"] and off is None and near_origin:
            off = p["t"]
        if landed is None and not near_origin and touched_down(f, p):
            landed = p["t"]
        if landed is not None and p["t"] - landed > TAXI_KEEP_S:
            break
        out.append(p)
    return out, off, landed


def commentary(flights, tracks, tz):
    narrator = Narrator(flights, tz)
    start = min(pts[0]["t"] for pts in tracks.values())
    end = max(pts[-1]["t"] for pts in tracks.values())
    grid = {start + i * STEP_S for i in range(int((end - start) // STEP_S) + 1)}
    fixes = {p["t"] for pts in tracks.values() for p in pts}
    events = []
    for t in sorted(grid | fixes):
        events += narrator.update(t, {fid: position_at(pts, t) for fid, pts in tracks.items()})
    return events


def pack(p, t0):
    r = lambda v, n=0: None if v is None else round(v, n) if n else round(v)
    alt = None if p["alt"] is None else round(p["alt"] / 25) * 25
    return [round(p["t"] - t0), r(p["lat"], 4), r(p["lon"], 4), alt, r(p["gs"]), r(p["track"]), r(p["rate"]),
            1 if p["ground"] else 0]


def build(cfg, record_dir):
    record_dir = Path(record_dir)
    tracks, meta, flights = {}, {}, []
    for f in cfg["flights"]:
        trace_file, fix_file = record_dir / f"{f['id']}.trace.json", record_dir / f"{f['id']}.jsonl"
        trace = from_trace(trace_file.read_bytes()) if trace_file.exists() else []
        fixes = from_jsonl(fix_file.read_text().splitlines()) if fix_file.exists() else []
        pts = leg(f, merge(trace, fixes))
        f = {**f, "reports_ground": reports_ground(f, pts)}
        flights.append(f)
        pts, off, landed = trim(f, pts)
        if not pts:
            raise ValueError(f"no track data for flight {f['id']} in {record_dir}")
        tracks[f["id"]], meta[f["id"]] = pts, {"off": off or f.get("off"), "landed": landed}
    events = commentary(flights, tracks, cfg.get("tz"))
    rc = recap(flights, tracks, {fid: m["landed"] for fid, m in meta.items()})
    t0 = int(min(pts[0]["t"] for pts in tracks.values()))
    zone = ZoneInfo(cfg["tz"]) if cfg.get("tz") else None
    start = datetime.fromtimestamp(t0, zone)
    rel = lambda t: None if t is None else round(t - t0)
    return {
        "title": cfg["title"],
        "clock0": start.hour * 3600 + start.minute * 60 + start.second,
        "tz_label": start.strftime("%Z"),
        "fields": FIELDS,
        "flights": [{
            "id": f["id"], "who": f["who"], "label": f["label"], "color": f["color"],
            "from": f["from"], "to": f["to"], "sched_arr": rel(f.get("sched_arr")),
            "off": rel(meta[f["id"]]["off"]), "landed": rel(meta[f["id"]]["landed"]),
            "points": [pack(p, t0) for p in tracks[f["id"]]],
        } for f in cfg["flights"]],
        "events": [[rel(t), text] for t, text in events],
        "recap": rc and {**rc, "landed": {k: rel(v) for k, v in rc["landed"].items()},
                         "start": rel(rc["start"]), "end": rel(rc["end"]),
                         "gap": [[rel(t), g] for t, g in rc["gap"]],
                         "closest": rc["closest"] and {**rc["closest"], "t": rel(rc["closest"]["t"])},
                         "tracks": {k: [[rel(p[0]), *p[1:]] for p in v] for k, v in rc["tracks"].items()}},
        "attribution": "ADS-B data: adsb.lol (ODbL 1.0).",
    }
