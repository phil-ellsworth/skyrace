""""How the finish happened": the last minutes of the race, for the animated finish replay.

The winner's projected lead over time, the closest approach, top speeds, and both tracks
thinned to one fix every few seconds. Built from timestamped fixes, so the live server and
the replay builder produce the same recap.
"""
from .geo import distance_nm
from .narrator import eta, past_climb
from .tracks import position_at

STEP_S = 30
WINDOW_S = 25 * 60
THIN_S = 8


def _thin(pts, start, end):
    out = []
    for p in pts:
        if start <= p["t"] <= end and p.get("lat") is not None and (not out or p["t"] - out[-1][0] >= THIN_S):
            out.append([round(p["t"]), round(p["lat"], 4), round(p["lon"], 4), round(p.get("alt") or 0),
                        round(p.get("gs") or 0), round(p.get("track") or 0)])
    return out


def recap(flights, tracks, landed, window_s=WINDOW_S):
    """flights: config dicts; tracks: {id: [fix, ...]} sorted by t; landed: {id: t or None}."""
    down = sorted((t, f["id"]) for f in flights if (t := landed.get(f["id"])))
    if not down:
        return None
    order = [fid for _, fid in down] + [f["id"] for f in flights if not landed.get(f["id"])]
    win, run = order[0], order[1]
    by_id = {f["id"]: f for f in flights}
    tw, tr = tracks.get(win) or [], tracks.get(run) or []
    if not tw or not tr:
        return None
    finish = max(t for t in (landed.get(win), landed.get(run), min(tw[-1]["t"], tr[-1]["t"])) if t)
    start = max(tw[0]["t"], tr[0]["t"], landed[win] - window_s)
    gap, closest = [], None
    t = start
    while t <= finish:
        a, b = position_at(tw, t), position_at(tr, t)
        if a and b:
            if (a.get("alt") or 0) > 500 and (b.get("alt") or 0) > 500:
                d = distance_nm(a["lat"], a["lon"], b["lat"], b["lon"])
                if closest is None or d < closest["nm"]:
                    closest = {"nm": round(d, 1), "t": t}
            ea = landed[win] if landed[win] <= t else eta(by_id[win], a, t)
            eb = landed[run] if landed.get(run) and landed[run] <= t else eta(by_id[run], b, t)
            if ea and eb and t <= landed[win] and past_climb(by_id[win], a, True) and past_climb(by_id[run], b, True):
                gap.append([t, round((eb - ea) / 60, 2)])
        t += STEP_S
    if landed.get(run):
        gap.append([landed[run], round((landed[run] - landed[win]) / 60, 2)])
    top = {fid: round(max((p.get("gs") or 0 for p in tracks[fid] if not p.get("ground")), default=0)) for fid in (win, run)}
    dest = by_id[win]["to"]
    return {"winner": win, "runner": run, "landed": {win: landed.get(win), run: landed.get(run)},
            "start": start, "end": finish + 20, "to": [dest["lat"], dest["lon"]], "to_code": dest["code"],
            "gap": gap, "closest": closest, "max_gs": top,
            "tracks": {fid: _thin(pts, start - 60, finish + 60) for fid, pts in ((win, tw), (run, tr))}}
