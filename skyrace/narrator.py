"""Turns a stream of position snapshots into race commentary: one line per key moment.

Pure logic, no I/O: feed it snapshots, get back (t, text) events. The live server
and the replay builder share it, so the demo shows exactly what the live map would.
"""
from datetime import datetime
from itertools import combinations
from zoneinfo import ZoneInfo

from .geo import angle_diff, distance_nm

APPROACH_SLACK_S = 6 * 60
INTERCEPT_MARKS_NM = (100, 25)
CRUISE_FT = 18000


def eta(f, pos, now):
    """Rough arrival: distance to go at current ground speed, plus a few minutes for the approach."""
    if not pos or pos.get("ground") or (pos.get("gs") or 0) < 120:
        return None
    return now + to_go(f, pos) / pos["gs"] * 3600 + APPROACH_SLACK_S


def to_go(f, pos):
    return distance_nm(pos["lat"], pos["lon"], f["to"]["lat"], f["to"]["lon"])


def past_climb(f, pos, first=False):
    """Level at cruise, or first seen already en route (so the climb can't skew the ETA)."""
    if not pos or pos.get("ground"):
        return False
    if first and distance_nm(pos["lat"], pos["lon"], f["from"]["lat"], f["from"]["lon"]) > 60:
        return True
    return (pos.get("alt") or 0) >= CRUISE_FT and abs(pos.get("rate") or 0) < 500


def touched_down(f, pos):
    """On the runway at the destination. ADS-B often never reports "ground" on landing, so a fix
    below 150 ft within 4 nm of the airport counts (a 3° glide path is ~1,300 ft at 4 nm), unless
    the flight's recorded track is known to report ground (f["reports_ground"]): uncorrected baro
    altitude reads a few hundred feet low on a high-pressure day, which fires half a minute early."""
    alt = pos.get("alt")
    low = alt is not None and alt <= 150 and not f.get("reports_ground")
    return to_go(f, pos) < 4 and (bool(pos.get("ground")) or low)


class Narrator:
    def __init__(self, flights, tz=None):
        self.flights = flights
        self.tz = ZoneInfo(tz) if tz else None
        self.seen = {f["id"]: {"hist": []} for f in flights}
        self.race = {"leader": None, "pending": None, "gap": None, "photo": False, "sep": set(), "card": False}

    def clock(self, t):
        return datetime.fromtimestamp(t, self.tz).strftime("%-I:%M %p")

    def update(self, now, positions):
        """positions: {flight id: pos dict or None}. Returns a list of (t, text)."""
        out = []
        say = lambda text: out.append((now, text))
        for f in self.flights:
            self._flight(f, positions.get(f["id"]), now, say)
        self._race(positions, now, say)
        return out

    def _flight(self, f, p, now, say):
        s = self.seen[f["id"]]
        if not p or p.get("lat") is None:
            return
        who, dest = f["who"], f["to"]["code"]
        left = to_go(f, p)
        first = "first" not in s
        s.setdefault("first", now)
        h = s["hist"]
        h.append((now, p.get("track") or 0, p.get("ground")))
        del h[:-12]

        def once(key):
            if key in s:
                return False
            s[key] = now
            return True

        if past_climb(f, p, first):
            s["cruise"] = True
        from_origin = distance_nm(p["lat"], p["lon"], f["from"]["lat"], f["from"]["lon"])
        if p.get("ground"):
            s["was_ground"] = True
        elif (s.get("was_ground") or (first and from_origin < 30)) and from_origin < 60 and once("takeoff"):
            say(f"🛫 {who} is off from {f['from']['code']}, {round(left)} nm to {dest}.")
        if not p.get("ground") and (p.get("rate") or 0) < -800 and left < 250 and once("descent"):
            say(f"⬇️ {who} started the descent into {dest}, {round(left)} nm out.")
        if not p.get("ground") and left < 25 and once("final"):
            say(f"🛬 {who} is on final into {dest}, {round(left)} nm out at {round(p.get('alt') or 0):,} ft.")
        if not p.get("ground") and len(h) >= 10 and "final" not in s:
            turned = sum(angle_diff(h[i][1], h[i - 1][1]) for i in range(len(h) - 9, len(h)))
            if turned > 300 and now - s.get("holding", 0) > 1200:
                s["holding"] = now
                say(f"🔁 {who} is circling {round(left)} nm from {dest}: looks like a holding pattern.")
        if touched_down(f, p) and once("landed"):
            s["landed_t"] = p.get("t", now)
            first_down = not any("landed" in self.seen[o["id"]] for o in self.flights if o is not f)
            tail = " First one down: wins the race! 🏆" if first_down else ""
            say(f"✅ {who} landed at {dest} at {self.clock(s['landed_t'])}.{tail}")

    def _race(self, positions, now, say):
        r = self.race
        live = [(f, positions.get(f["id"])) for f in self.flights]
        if any("landed" in self.seen[f["id"]] for f in self.flights):
            if all("landed" in self.seen[f["id"]] for f in self.flights) and not r["card"]:
                r["card"] = True
                say("🏁 Everyone is down. Final race card is up.")
            return
        etas = {f["id"]: eta(f, p, now) for f, p in live}
        if all(etas.values()) and all("cruise" in self.seen[f["id"]] for f in self.flights):
            order = sorted(self.flights, key=lambda f: etas[f["id"]])
            lead, second = order[0], order[1]
            gap = round((etas[second["id"]] - etas[lead["id"]]) / 60)
            if r["leader"] and lead["id"] != r["leader"] and gap >= 1:
                r["pending"] = (r["pending"] or 0) + 1
                if r["pending"] >= 2:
                    say(f"🔄 Lead change! {lead['who']} now leads {second['who']} by {gap} min.")
                    r["leader"], r["pending"], r["gap"] = lead["id"], None, gap
            else:
                r["pending"] = None
                if r["leader"] is None:
                    r["leader"] = lead["id"]
                    say(f"🏁 Everyone is up and cruising. {lead['who']} leads by {gap} min.")
                elif lead["id"] == r["leader"]:
                    if gap <= 3 and not r["photo"]:
                        r["photo"] = True
                        say(f"📸 Photo finish: {lead['who']} leads by just {gap} min.")
                    r["gap"] = gap
        for (fa, pa), (fb, pb) in combinations(live, 2):
            if not pa or not pb or pa.get("ground") or pb.get("ground"):
                continue
            sep = distance_nm(pa["lat"], pa["lon"], pb["lat"], pb["lon"])
            key = (fa["id"], fb["id"])
            crossed = [m for m in INTERCEPT_MARKS_NM if sep < m and (key, m) not in r["sep"]]
            if crossed:
                r["sep"].update((key, m) for m in INTERCEPT_MARKS_NM if m >= min(crossed))
                say(f"🎯 Intercept: {fa['who']} and {fb['who']} are {round(sep)} nm apart. Wave out the window 👋")
