"""A flight's fixes as a time series."""
from bisect import bisect_right

from .geo import bearing

FIELDS = ["t", "lat", "lon", "alt", "gs", "track", "rate", "ground"]


def position_at(pts, t):
    """Linear interpolation between fixes; None before the first fix."""
    times = [p["t"] for p in pts]
    i = bisect_right(times, t)
    if i == 0:
        return None
    a = pts[i - 1]
    if i == len(pts):
        return dict(a)
    b = pts[i]
    k = (t - a["t"]) / (b["t"] - a["t"])
    p = {key: a[key] + (b[key] - a[key]) * k if isinstance(a[key], (int, float)) and isinstance(b[key], (int, float))
         and not isinstance(a[key], bool) else a[key] for key in FIELDS}
    if a["lat"] != b["lat"] or a["lon"] != b["lon"]:
        p["track"] = bearing(a["lat"], a["lon"], b["lat"], b["lon"])
    p["t"] = t
    return p
