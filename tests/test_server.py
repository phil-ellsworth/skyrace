import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from skyrace import server
from tests.helpers import T0, race_cfg


class Live(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.said = []
        self.race = server.Race(race_cfg(), record_dir=self.tmp.name, notify=lambda t, s: self.said.append(s))

    def tearDown(self):
        self.tmp.cleanup()

    def test_ingest_records_lands_and_hides_callsigns(self):
        air = {"lat": 37.0, "lon": -121.0, "alt": 5000, "ground": False, "gs": 200, "track": 300, "rate": -1000}
        self.race.ingest({"a": air, "b": None}, T0)
        self.race.ingest({"a": {**air, "lat": 37.6198, "lon": -122.3748, "alt": 0, "ground": True, "gs": 20}}, T0 + 60)
        snap = self.race.snapshot()
        a = snap["flights"][0]
        self.assertEqual(a["landed"], T0 + 60)
        self.assertEqual(a["max_gs"], 200)
        self.assertNotIn("callsign", a)
        self.assertNotIn("TEST1", json.dumps(snap))
        self.assertEqual(len(Path(self.tmp.name, "a.jsonl").read_text().splitlines()), 2)
        self.assertTrue(any("landed at SFO" in s for s in self.said), self.said)

    def test_http_api_and_static(self):
        httpd = server.serve(0, race=None)
        server.Handler.race = self.race
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        try:
            data = json.loads(urllib.request.urlopen(f"{base}/api/race").read())
            self.assertEqual(data["title"], "Race to SFO")
            self.assertIsNone(json.loads(urllib.request.urlopen(f"{base}/api/recap").read()))
            page = urllib.request.urlopen(f"{base}/").read().decode()
            self.assertIn("app.js", page)
            sample = json.loads(urllib.request.urlopen(f"{base}/replays/sample-race.json").read())
            self.assertGreaterEqual(len(sample["flights"]), 2)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
