"""Race config: which flights to follow, how to label them, where they are going."""
import json
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
AIRPORTS = json.loads((HERE / "airports.json").read_text())
COLORS = ["#38bdf8", "#f472b6", "#a3e635", "#fbbf24", "#c084fc", "#fb923c"]


def airport(spec):
    """Accept "SFO" or {"code": "SFO", "lat": .., "lon": ..}."""
    if isinstance(spec, dict):
        code = spec.get("code", "")
        if "lat" in spec and "lon" in spec:
            return {"code": code, "lat": float(spec["lat"]), "lon": float(spec["lon"])}
        spec = code
    code = str(spec).upper()
    if code not in AIRPORTS:
        raise ValueError(f"unknown airport {code!r}: give it as {{\"code\": ..., \"lat\": ..., \"lon\": ...}}")
    lat, lon = AIRPORTS[code]
    return {"code": code, "lat": lat, "lon": lon}


def parse_time(value, tz, today=None):
    """"15:16" (today, in the race timezone) or a full ISO timestamp, to epoch seconds."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    zone = ZoneInfo(tz) if tz else None
    if len(value) <= 5 and ":" in value:
        h, m = map(int, value.split(":"))
        day = today or datetime.now(zone).date()
        return datetime.combine(day, dtime(h, m), zone).timestamp()
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None and zone:
        dt = dt.replace(tzinfo=zone)
    return dt.timestamp()


def load(path_or_obj):
    raw = path_or_obj if isinstance(path_or_obj, dict) else json.loads(Path(path_or_obj).read_text())
    if isinstance(raw, list):
        raw = {"flights": raw}
    tz = raw.get("tz")
    flights = []
    for i, f in enumerate(raw["flights"]):
        cs = (f.get("callsign") or "").strip().upper()
        if not cs:
            raise ValueError(f"flight {i + 1} needs a callsign (the ADS-B ident, e.g. ICAO airline code + number)")
        flights.append({
            "id": f.get("id") or chr(ord("a") + i),
            "callsign": cs,
            "label": f.get("label") or cs,
            "who": f.get("who") or f"Plane {chr(ord('A') + i)}",
            "color": f.get("color") or COLORS[i % len(COLORS)],
            "from": airport(f["from"]),
            "to": airport(f["to"]),
            "sched_arr": parse_time(f.get("sched_arr"), tz),
            "off": parse_time(f.get("off"), tz),
        })
    if len(flights) < 2:
        raise ValueError("a race needs at least two flights")
    dests = {f["to"]["code"] for f in flights}
    title = raw.get("title") or (f"Race to {dests.pop()}" if len(dests) == 1 else "Race")
    return {"title": title, "tz": tz, "flights": flights}
