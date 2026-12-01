"""skyrace: race your friends' flights on a live map.

  python3 -m skyrace demo                         replay the bundled sample race
  python3 -m skyrace live flights.json            follow real flights live
  python3 -m skyrace build-replay flights.json runs/today -o race.json
  python3 -m skyrace replay race.json             play back a replay file
  python3 -m skyrace find --from IAD,DCA,BWI --to SFO --arrive 15:45 --tz America/Los_Angeles
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, find, notify, replay, server, sources


def _serve(httpd, url):
    print(f"skyrace on {url}  (Ctrl-C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def cmd_demo(a):
    httpd = server.serve(a.port, a.host)
    _serve(httpd, f"http://{a.host}:{a.port}/?replay=replays/sample-race.json")


def cmd_replay(a):
    f = Path(a.file).resolve()
    httpd = server.serve(a.port, a.host, data_dir=f.parent)
    _serve(httpd, f"http://{a.host}:{a.port}/?replay=data/{f.name}")


def cmd_live(a):
    cfg = config.load(a.config)
    record = a.record or f"runs/{datetime.now().strftime('%Y%m%d-%H%M')}"
    race = server.Race(cfg, record_dir=record, notify=notify.from_env(), interval=a.interval)
    httpd = server.serve(a.port, a.host, race=race)
    print(f"recording to {record}/", flush=True)
    _serve(httpd, f"http://{a.host}:{a.port}/")


def cmd_build(a):
    cfg = config.load(a.config)
    out = replay.build(cfg, a.record)
    Path(a.out).write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    print(f"wrote {a.out}: {sum(len(f['points']) for f in out['flights'])} fixes, {len(out['events'])} events")


def cmd_find(a):
    dest = config.airport(a.to)
    origins = [config.airport(c) for c in a.origins.split(",")]
    arrive = config.parse_time(a.arrive, a.tz) if a.arrive else None
    try:
        planes = sources.opensky_states(find.corridor_bbox(origins, dest))
    except Exception as e:
        sys.exit(f"could not fetch aircraft from OpenSky: {e}")
    hits = find.rank(planes, origins, dest, arrive, now=time.time(), tolerance_s=a.tolerance * 60)
    zone = ZoneInfo(a.tz) if a.tz else None
    if not hits:
        print("no plane fits that route right now")
    for h in hits[:a.top]:
        late = "" if h["late_min"] is None else f"  {h['late_min']:+d} min vs. expected"
        print(f"{h['callsign']:<9} from {h['origin']}  {h['off_route_nm']:>3} nm off route  {h['to_go_nm']:>5} nm to go  "
              f"ETA {datetime.fromtimestamp(h['eta'], zone).strftime('%H:%M')}{late}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="skyrace", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def web(sp):
        sp.add_argument("--port", type=int, default=8805)
        sp.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to open it to your network")

    web(sub.add_parser("demo", help="replay the bundled sample race"))
    sp = sub.add_parser("replay", help="play back a replay file")
    sp.add_argument("file")
    web(sp)
    sp = sub.add_parser("live", help="follow real flights live")
    sp.add_argument("config", help="flights.json")
    sp.add_argument("--record", help="folder for the position log (default runs/<timestamp>)")
    sp.add_argument("--interval", type=int, default=10, help="seconds between polls (default 10; be kind)")
    web(sp)
    sp = sub.add_parser("build-replay", help="turn a recorded race into a replay file")
    sp.add_argument("config")
    sp.add_argument("record", help="folder written by `live`")
    sp.add_argument("-o", "--out", default="race.json")
    sp = sub.add_parser("find", help="which plane in the sky is flying this route?")
    sp.add_argument("--from", dest="origins", required=True, help="origin airport(s), comma-separated")
    sp.add_argument("--to", required=True)
    sp.add_argument("--arrive", help="expected arrival, HH:MM in --tz")
    sp.add_argument("--tz", help="timezone for --arrive and the output, e.g. America/Los_Angeles")
    sp.add_argument("--tolerance", type=int, default=45, help="minutes either side of --arrive")
    sp.add_argument("--top", type=int, default=5)
    a = p.parse_args(argv)
    {"demo": cmd_demo, "replay": cmd_replay, "live": cmd_live, "build-replay": cmd_build, "find": cmd_find}[a.cmd](a)


if __name__ == "__main__":
    main()
