""""Which flight is my friend on?" Find planes that look like they're flying a given route.

From one snapshot of every aircraft in the sky, keep the ones that are
  - close to the great circle from one of the origin airports to the destination,
  - somewhere between the two (not past either end),
  - pointed at the destination, give or take,
  - due in near the arrival time you were told,
and rank them by how well they fit. No flight plans or schedules needed.
"""
from .geo import along_track_nm, angle_diff, bearing, cross_track_nm, distance_nm
from .narrator import APPROACH_SLACK_S

MAX_OFF_ROUTE_NM = 80
MAX_HEADING_OFF = 30
MIN_GS = 150


def rank(aircraft, origins, dest, arrive_t=None, now=0, tolerance_s=45 * 60):
    """aircraft: dicts with callsign, lat, lon, gs, track, ground. origins/dest: airport dicts."""
    hits = []
    for a in aircraft:
        if a.get("ground") or (a.get("gs") or 0) < MIN_GS or a.get("track") is None:
            continue
        left = distance_nm(a["lat"], a["lon"], dest["lat"], dest["lon"])
        heading_off = angle_diff(a["track"], bearing(a["lat"], a["lon"], dest["lat"], dest["lon"]))
        if heading_off > MAX_HEADING_OFF:
            continue
        eta = now + left / a["gs"] * 3600 + APPROACH_SLACK_S
        late = None if arrive_t is None else (eta - arrive_t)
        if late is not None and abs(late) > tolerance_s:
            continue
        best = None
        for o in origins:
            total = distance_nm(o["lat"], o["lon"], dest["lat"], dest["lon"])
            along = along_track_nm(a["lat"], a["lon"], o["lat"], o["lon"], dest["lat"], dest["lon"])
            off = cross_track_nm(a["lat"], a["lon"], o["lat"], o["lon"], dest["lat"], dest["lon"])
            if -20 <= along <= total + 20 and off <= MAX_OFF_ROUTE_NM and (best is None or off < best[1]):
                best = (o["code"], off)
        if not best:
            continue
        score = best[1] / 10 + heading_off / 5 + (abs(late) / 300 if late is not None else 0)
        hits.append({"callsign": a.get("callsign", "?"), "origin": best[0], "off_route_nm": round(best[1]),
                     "heading_off": round(heading_off), "to_go_nm": round(left), "eta": eta,
                     "late_min": None if late is None else round(late / 60), "score": round(score, 2)})
    return sorted(hits, key=lambda h: h["score"])


def corridor_bbox(origins, dest, pad=3.0):
    lats = [p["lat"] for p in [*origins, dest]]
    lons = [p["lon"] for p in [*origins, dest]]
    return (min(lats) - pad, min(lons) - pad, max(lats) + pad, max(lons) + pad)
