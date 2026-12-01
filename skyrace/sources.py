"""Free ADS-B sources: adsb.lol (primary) and OpenSky Network (fallback for current positions).

adsb.lol data is © adsb.lol contributors under ODbL 1.0. OpenSky data comes from
The OpenSky Network, https://opensky-network.org. Both are free, community-run
services: keep polling slow and back off when they say so.
"""
import json
import sys
import time
import urllib.error
import urllib.request

USER_AGENT = "skyrace/0.1 (hobby flight race map)"
ADSB_LOL = "https://api.adsb.lol/v2"
OPENSKY = "https://opensky-network.org/api"
FT_PER_M = 3.28084
KT_PER_MS = 1.94384
FPM_PER_MS = 196.85


class RateLimited(Exception):
    pass


_backoff = {}
_last_fallback = [0.0]
FALLBACK_EVERY_S = 300


def get_json(url, timeout=12):
    host = url.split("/")[2]
    if time.time() < _backoff.get(host, 0):
        raise RateLimited(host)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            wait = int(e.headers.get("Retry-After") or e.headers.get("X-Rate-Limit-Retry-After-Seconds") or 600)
            _backoff[host] = time.time() + min(wait, 3600)
            raise RateLimited(f"{host} for {wait}s") from e
        raise


def _from_adsb_lol(a):
    alt = a.get("alt_baro")
    return {"lat": a.get("lat"), "lon": a.get("lon"), "alt": 0 if alt == "ground" else alt,
            "ground": alt == "ground", "gs": a.get("gs"), "track": a.get("track"),
            "rate": a.get("baro_rate") or a.get("geom_rate"), "type": a.get("t"),
            "hex": a.get("hex"), "src": "adsb.lol"}


def _from_opensky_state(s):
    return {"lat": s[6], "lon": s[5], "alt": round((s[7] or 0) * FT_PER_M), "ground": bool(s[8]),
            "gs": round((s[9] or 0) * KT_PER_MS), "track": s[10], "rate": round((s[11] or 0) * FPM_PER_MS),
            "type": None, "hex": s[0], "src": "OpenSky"}


def area(lat, lon, radius_nm=250):
    """Every aircraft within `radius_nm` of a point (one adsb.lol call), keyed by callsign."""
    ac = get_json(f"{ADSB_LOL}/point/{lat}/{lon}/{min(250, int(radius_nm))}").get("ac") or []
    out = {}
    for a in ac:
        cs = (a.get("flight") or "").strip().upper()
        if cs and a.get("lat") is not None:
            out[cs] = _from_adsb_lol(a)
    return out


def by_callsign(cs):
    try:
        ac = get_json(f"{ADSB_LOL}/callsign/{cs}").get("ac") or []
        ac = [a for a in ac if a.get("lat") is not None]
        if ac:
            return _from_adsb_lol(ac[0])
    except Exception as e:
        print(f"adsb.lol {cs}: {e}", file=sys.stderr)
    if time.time() - _last_fallback[0] < FALLBACK_EVERY_S:
        return None
    _last_fallback[0] = time.time()
    try:
        states = get_json(f"{OPENSKY}/states/all?lamin=15&lomin=-170&lamax=72&lomax=-50").get("states") or []
        for s in states:
            if (s[1] or "").strip().upper() == cs and s[5] is not None:
                return _from_opensky_state(s)
    except Exception as e:
        print(f"opensky {cs}: {e}", file=sys.stderr)
    return None


def opensky_states(bbox):
    """All OpenSky state vectors in (lamin, lomin, lamax, lomax), as position dicts with a callsign."""
    lamin, lomin, lamax, lomax = bbox
    states = get_json(f"{OPENSKY}/states/all?lamin={lamin}&lomin={lomin}&lamax={lamax}&lomax={lomax}", timeout=30)
    out = []
    for s in states.get("states") or []:
        if s[5] is None or s[6] is None:
            continue
        out.append({**_from_opensky_state(s), "callsign": (s[1] or "").strip().upper()})
    return out
