"""Live mode: poll free ADS-B data for each flight, record it, narrate it, serve the map."""
import json
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import sources
from .geo import distance_nm
from .narrator import Narrator, touched_down
from .recap import recap
from .tracks import FIELDS

STATIC = Path(__file__).parent / "static"
MAX_TRAIL = 4000


class Race:
    def __init__(self, cfg, record_dir=None, notify=None, interval=10):
        self.cfg, self.interval, self.notify = cfg, interval, notify or (lambda t, s: None)
        self.record = Path(record_dir) if record_dir else None
        if self.record:
            self.record.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.state = {f["id"]: {"pos": None, "trail": [], "landed": None, "off": None, "max_gs": 0, "max_alt": 0}
                      for f in cfg["flights"]}
        self.events = []
        self.fixes = {f["id"]: [] for f in cfg["flights"]}
        self.narrator = Narrator(cfg["flights"], cfg.get("tz"))

    def fetch_all(self):
        found = {}
        for code, (lat, lon) in {f["to"]["code"]: (f["to"]["lat"], f["to"]["lon"]) for f in self.cfg["flights"]}.items():
            try:
                found.update(sources.area(lat, lon))
            except Exception as e:
                print(f"area scan near {code}: {e}", file=sys.stderr)
        return {f["id"]: found.get(f["callsign"]) or sources.by_callsign(f["callsign"]) for f in self.cfg["flights"]}

    def ingest(self, positions, now):
        with self.lock:
            for f in self.cfg["flights"]:
                p, st = positions.get(f["id"]), self.state[f["id"]]
                if not p or p.get("lat") is None:
                    continue
                p = {**p, "t": p.get("t", now)}
                st["pos"] = {**(st["pos"] or {}), **{k: v for k, v in p.items() if v is not None}}
                st["trail"] = (st["trail"] + [[round(p["lat"], 4), round(p["lon"], 4)]])[-MAX_TRAIL:]
                self.fixes[f["id"]] = (self.fixes[f["id"]] + [{k: p.get(k) for k in FIELDS}])[-MAX_TRAIL:]
                st["max_gs"] = max(st["max_gs"], p.get("gs") or 0)
                st["max_alt"] = max(st["max_alt"], p.get("alt") or 0)
                near_origin = distance_nm(p["lat"], p["lon"], f["from"]["lat"], f["from"]["lon"]) < 30
                if not p.get("ground") and near_origin and not st["off"]:
                    st["off"] = p["t"]
                if touched_down(f, p):
                    st["landed"] = st["landed"] or p["t"]
                if self.record:
                    with open(self.record / f"{f['id']}.jsonl", "a") as fh:
                        keep = ("t", "lat", "lon", "alt", "ground", "gs", "track", "rate")
                        fh.write(json.dumps({k: p.get(k) for k in keep}) + "\n")
            news = self.narrator.update(now, {k: v["pos"] for k, v in self.state.items()})
            self.events = (self.events + news)[-50:]
        for t, text in news:
            self.notify(t, text)

    def run(self):
        while True:
            positions = self.fetch_all()
            self.ingest(positions, time.time())
            if all(st["landed"] for st in self.state.values()) and time.time() - max(
                    st["landed"] for st in self.state.values()) > 600:
                time.sleep(max(60, self.interval))
            time.sleep(self.interval)

    def recap(self):
        with self.lock:
            return recap(self.cfg["flights"], {k: list(v) for k, v in self.fixes.items()},
                         {k: st["landed"] for k, st in self.state.items()})

    def snapshot(self):
        with self.lock:
            flights = []
            for f in self.cfg["flights"]:
                st = self.state[f["id"]]
                flights.append({**{k: v for k, v in f.items() if k != "callsign"}, **st})
            return {"now": time.time(), "title": self.cfg["title"], "tz": self.cfg.get("tz"),
                    "flights": flights, "events": self.events}


class Handler(SimpleHTTPRequestHandler):
    race = None
    data_dir = None

    def log_message(self, *a):
        pass

    def translate_path(self, path):
        clean = path.split("?", 1)[0]
        if self.data_dir and clean.startswith("/data/"):
            target = (self.data_dir / clean[len("/data/"):]).resolve()
            if self.data_dir.resolve() in target.parents:
                return str(target)
        return super().translate_path(path)

    def do_GET(self):
        if self.path.startswith(("/api/race", "/api/recap")):
            if not self.race:
                self.send_error(404, "no live race (replay mode)")
                return
            data = self.race.recap() if self.path.startswith("/api/recap") else self.race.snapshot()
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def serve(port, host="127.0.0.1", race=None, data_dir=None):
    Handler.race, Handler.data_dir = race, Path(data_dir) if data_dir else None
    if race:
        threading.Thread(target=race.run, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), partial(Handler, directory=str(STATIC)))
    return httpd
