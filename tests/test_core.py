import gzip
import json
import tempfile
import unittest
from pathlib import Path

from skyrace import config, find, geo, replay
from skyrace.narrator import Narrator, touched_down
from tests.helpers import T0, fly, race_cfg

SFO, IAD, PHX = (config.airport(c) for c in ("SFO", "IAD", "PHX"))


def trace(pts, base):
    """Points in adsb.lol's readsb trace format."""
    return {"icao": "000000", "timestamp": base, "trace": [
        [p["t"] - base, p["lat"], p["lon"], "ground" if p["ground"] else p["alt"], p["gs"], p["track"], 0, p["rate"],
         None, "adsb_icao", None, None] for p in pts]}


class Geo(unittest.TestCase):
    def test_iad_sfo_distance(self):
        self.assertAlmostEqual(geo.distance_nm(IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"]), 2100, delta=15)

    def test_westbound_bearing(self):
        self.assertAlmostEqual(geo.bearing(IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"]), 285, delta=5)

    def test_point_on_route_has_no_cross_track(self):
        lat, lon = geo.project(IAD["lat"], IAD["lon"], geo.bearing(IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"]), 900)
        self.assertLess(geo.cross_track_nm(lat, lon, IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"]), 1)
        self.assertAlmostEqual(geo.along_track_nm(lat, lon, IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"]), 900, delta=1)


class Config(unittest.TestCase):
    def test_airports_by_code_and_defaults(self):
        cfg = race_cfg()
        self.assertEqual(cfg["title"], "Race to SFO")
        self.assertEqual([f["id"] for f in cfg["flights"]], ["a", "b"])
        self.assertEqual(cfg["flights"][1]["from"]["code"], "IAD")

    def test_needs_two_flights(self):
        with self.assertRaises(ValueError):
            config.load({"flights": [{"callsign": "X1", "from": "PHX", "to": "SFO"}]})

    def test_unknown_airport(self):
        with self.assertRaises(ValueError):
            config.airport("QQQ")


class Narration(unittest.TestCase):
    def run_race(self):
        cfg = race_cfg()
        a = fly(PHX, SFO, T0 + 3 * 3600, T0 + 5.5 * 3600)
        b = fly(IAD, SFO, T0, T0 + 5.5 * 3600, gs=430)
        tracks = dict(zip(("a", "b"), (a, b)))
        return [text for _, text in replay.commentary(cfg["flights"], tracks, cfg["tz"])]

    def test_key_moments_in_order(self):
        texts = self.run_race()
        kinds = [t.split()[0] for t in texts]
        for k in ("🛫", "🏁", "⬇️", "🛬", "✅"):
            self.assertIn(k, kinds, texts)
        self.assertLess(kinds.index("⬇️"), kinds.index("🛬"))
        self.assertTrue(texts[-1].startswith("🏁 Everyone is down"), texts[-1])

    def test_only_first_lander_wins(self):
        wins = [t for t in self.run_race() if "wins the race" in t]
        self.assertEqual(len(wins), 1)

    def test_touchdown_counts_before_the_ground_flag_flips(self):
        f = race_cfg()["flights"][0]
        rollout = {"lat": 37.6084, "lon": -122.3506, "alt": -75, "ground": False, "gs": 155}
        self.assertTrue(touched_down(f, rollout))
        self.assertFalse(touched_down(f, {**rollout, "alt": 1800, "lat": 37.55, "lon": -122.2}))

    def test_intercept_fires_once_per_mark(self):
        n = Narrator(race_cfg()["flights"])
        p = lambda lat, lon: {"lat": lat, "lon": lon, "alt": 30000, "ground": False, "gs": 400, "track": 270, "rate": 0}
        first = n.update(T0, {"a": p(37.0, -119.0), "b": p(37.0, -119.5)})
        again = n.update(T0 + 15, {"a": p(37.0, -119.0), "b": p(37.0, -119.4)})
        self.assertEqual(sum("Intercept" in t for _, t in first), 1)
        self.assertFalse(any("Intercept" in t for _, t in again))


class Find(unittest.TestCase):
    def test_picks_the_plane_on_the_route_with_the_right_eta(self):
        hdg = geo.bearing(IAD["lat"], IAD["lon"], SFO["lat"], SFO["lon"])
        lat, lon = geo.project(IAD["lat"], IAD["lon"], hdg, 1200)
        on_route_hdg = geo.bearing(lat, lon, SFO["lat"], SFO["lon"])
        left = geo.distance_nm(lat, lon, SFO["lat"], SFO["lon"])
        arrive = T0 + left / 450 * 3600 + 6 * 60
        planes = [
            {"callsign": "RIGHT1", "lat": lat, "lon": lon, "gs": 450, "track": on_route_hdg},
            {"callsign": "LATE1", "lat": lat, "lon": lon, "gs": 250, "track": on_route_hdg},
            {"callsign": "EAST1", "lat": lat, "lon": lon, "gs": 450, "track": (on_route_hdg + 180) % 360},
            {"callsign": "OFF1", "lat": lat + 4, "lon": lon, "gs": 450, "track": on_route_hdg},
            {"callsign": "PARKED", "lat": lat, "lon": lon, "gs": 0, "track": 0, "ground": True},
        ]
        hits = find.rank(planes, [IAD, config.airport("DCA"), config.airport("BWI")], SFO, arrive, now=T0)
        self.assertEqual([h["callsign"] for h in hits], ["RIGHT1"])
        self.assertEqual(hits[0]["origin"], "IAD")


class Replay(unittest.TestCase):
    def test_build_is_relative_and_anonymous(self):
        cfg = race_cfg()
        a = fly(PHX, SFO, T0 + 3 * 3600, T0 + 5.5 * 3600)
        b = fly(IAD, SFO, T0, T0 + 5.5 * 3600, gs=430)
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.jsonl").write_text("\n".join(json.dumps(p) for p in a))
            earlier = fly(SFO, IAD, T0 - 7 * 3600, T0 - 2 * 3600)
            Path(d, "b.trace.json").write_bytes(gzip.compress(json.dumps(trace(earlier + b, T0 - 8 * 3600)).encode()))
            out = replay.build(cfg, d)
        blob = json.dumps(out)
        self.assertNotIn("TEST1", blob)
        self.assertNotIn("TEST2", blob)
        self.assertEqual(min(f["points"][0][0] for f in out["flights"]), 0)
        self.assertIsNotNone(out["flights"][0]["landed"])
        self.assertTrue(any("wins the race" in e[1] for e in out["events"]))
        rc = out["recap"]
        self.assertEqual((rc["winner"], rc["runner"]), ("a", "b"))
        final_gap = (rc["landed"]["b"] - rc["landed"]["a"]) / 60
        self.assertAlmostEqual(rc["gap"][-1][1], final_gap, places=1)
        self.assertGreater(len(rc["gap"]), 10)
        gs = [p[4] for p in out["flights"][1]["points"] if not p[7]]
        self.assertTrue(400 < max(gs) < 460, max(gs))
        b_pts = out["flights"][1]["points"]
        self.assertEqual((b_pts[0][0], b_pts[0][7]), (0, 1))
        self.assertEqual(out["flights"][1]["off"], 60)

    def test_margin_matches_the_wall_clock_seconds(self):
        cfg = race_cfg()
        a = fly(PHX, SFO, T0 + 3 * 3600 + 0.45, T0 + 5.5 * 3600)
        b = fly(IAD, SFO, T0 + 0.3, T0 + 5.5 * 3600, gs=430)
        b[0]["t"] = T0 - 0.1
        landed = {fid: replay.trim(f, pts)[2] for f, (fid, pts) in zip(cfg["flights"], (("a", a), ("b", b)))}
        with tempfile.TemporaryDirectory() as d:
            for fid, pts in (("a", a), ("b", b)):
                Path(d, f"{fid}.jsonl").write_text("\n".join(json.dumps(p) for p in pts))
            out = replay.build(cfg, d)
        rc = out["recap"]["landed"]
        self.assertEqual(abs(rc["b"] - rc["a"]), abs(round(landed["b"]) - round(landed["a"])))

    def test_recorded_ground_report_beats_low_baro_altitude(self):
        cfg = race_cfg()
        a = fly(PHX, SFO, T0, T0 + 2.5 * 3600)
        down = next(i for i, p in enumerate(a) if p["ground"] and i)
        flare = [{**a[down - 1], "t": a[down]["t"] - 30, "lat": 37.6084, "lon": -122.3506, "alt": -150},
                 {**a[down - 1], "t": a[down]["t"] - 15, "lat": 37.6130, "lon": -122.3620, "alt": -300}]
        a = a[:down] + flare + a[down:]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.trace.json").write_text(json.dumps(trace(a, T0)))
            Path(d, "b.jsonl").write_text("\n".join(json.dumps(p) for p in fly(IAD, SFO, T0, T0 + 6 * 3600)))
            out = replay.build(cfg, d)
        self.assertEqual(out["flights"][0]["landed"], round(a[down + 2]["t"] - T0))

    def test_fixes_only_fill_gaps_in_the_trace(self):
        trace_pts = [{"t": t, "lat": 37.0, "lon": -121.0} for t in (0, 10, 20, 200, 210)]
        fixes = [{"t": t, "lat": 37.1, "lon": -121.1} for t in (5, 15, 100, 205, 300)]
        self.assertEqual([p["t"] for p in replay.merge(trace_pts, fixes)], [0, 10, 20, 100, 200, 210, 300])


if __name__ == "__main__":
    unittest.main()
