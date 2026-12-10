from skyrace import config
from skyrace.geo import bearing, distance_nm, project

T0 = 1_000_000.0


def race_cfg():
    return config.load({"title": "Race to SFO", "tz": "America/Los_Angeles", "flights": [
        {"callsign": "TEST1", "who": "Me", "label": "PHX → SFO", "from": "PHX", "to": "SFO"},
        {"callsign": "TEST2", "who": "Friend", "label": "IAD → SFO", "from": "IAD", "to": "SFO"},
    ]})


def fly(origin, dest, start, end, gs=450, step=60, cruise=36000):
    """A straight great-circle flight: ground roll, climb, cruise, descent, landing, taxi."""
    pts, t = [], start
    lat, lon = origin["lat"], origin["lon"]
    pts.append({"t": t, "lat": lat, "lon": lon, "alt": 0, "ground": True, "gs": 10, "track": 0, "rate": 0})
    while t < end:
        t += step
        left = distance_nm(lat, lon, dest["lat"], dest["lon"])
        if left < 3:
            pts.append({"t": t, "lat": dest["lat"], "lon": dest["lon"], "alt": 0, "ground": True, "gs": 20, "track": 0, "rate": 0})
            continue
        speed = gs if left > 120 else max(160, gs * left / 120)
        hdg = bearing(lat, lon, dest["lat"], dest["lon"])
        lat, lon = project(lat, lon, hdg, min(left, speed * step / 3600))
        alt = cruise if left > 120 else max(800, cruise * left / 120)
        rate = -1500 if left <= 120 else 0
        pts.append({"t": t, "lat": lat, "lon": lon, "alt": alt, "ground": False, "gs": speed, "track": hdg, "rate": rate})
    return pts
