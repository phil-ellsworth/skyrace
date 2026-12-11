# skyrace

![The finish of a real race: Phoenix and Dulles converge on SFO, ending on PHOENIX WINS by 3:19](docs/img/finish.gif)

<sub>The finish of a real race, replayed from the recorded tracks: me on PHX → SFO ("Phoenix"), my friend
on IAD → SFO ("Dulles"), same afternoon. [MP4 version](docs/img/finish.mp4).</sub>

I vibe-coded this on a plane because my Steam Deck ran out of battery and my 20 W charger
couldn't keep up with it. So instead of gaming, I spent the flight on my phone telling my AI agent
what to build. A friend was flying into the same airport from the other side of the country, and
it turned into a race. I won by 3 minutes 19 seconds.

**Race your friend's flight.** A live map for two or more planes heading to the same airport,
built on free ADS-B data. It shows a race panel with countdowns, head-to-head stats, "intercept"
alerts when the planes get close, a final race card once everyone has landed, and an animated
replay of the finish.

## Quick start

Python 3.9+ and nothing else: no packages, no API keys.

```sh
git clone https://github.com/<you>/skyrace && cd skyrace
python3 -m skyrace demo
# open http://127.0.0.1:8805/?replay=replays/sample-race.json
```

That plays back the race in the GIFs from the recorded tracks. It needs no network apart from map
tiles. Use the scrubber to jump around, and the menu to choose a playback length. Once a plane has
landed, **🎬 Replay the finish** plays the finish replay below.

To follow real flights, copy `flights.example.json` to `flights.json`, put in each flight's
ADS-B callsign, and run:

```sh
python3 -m skyrace live flights.json
```

![The whole race replayed: one plane from Phoenix, one from Washington Dulles, both landing at SFO](docs/img/demo.gif)

<sub>The bundled race: both whole flights, gate to gate. [MP4 version](docs/img/demo.mp4).</sub>

## The story

On a travel day I asked my AI agent, over Discord from my phone, to build me a FlightAware
alternative. Within the hour a small watcher was posting my flight's status. Mid-flight I asked:
*"my friend is flying DC to SFO. Which flight are they on?"* The agent found my friend's plane
from free ADS-B positions alone and my friend confirmed it was right. Then I asked for a live map
of both planes, and it turned into a race. Most of it was built in about 30 minutes while I was
in the air. The finish replay came after we landed.

This repo is a clean rewrite of that map, made for anyone to run. The full write-up, with the
bumps along the way, is in [docs/blog-post.md](docs/blog-post.md).

<p>
<img src="docs/img/strip.png" alt="Five moments from the race: the lead, the descent, the intercept, the first landing, the final card">
</p>

## The finish replay

When everyone is down, the map replays the last ~30 minutes in about 13 seconds. It shows
both real tracks, the projected lead ticking down, callouts when the lead peaks, when the gap is
smallest and at the closest pass, a flash on each touchdown, and a "WINS by" card with the margin.

The GIF at the top of this page is the finish replay. In live mode it plays by itself once everyone
has landed.

## What it does

- **Race panel:** a countdown to each plane's estimated arrival, a crown for the leader, and the
  gap in minutes, which turns into **PHOTO FINISH** under 3 minutes.
- **Head to head:** speed, altitude and miles to go, with the leader of each row in gold.
- **Flight cards:** phase (climbing, cruising, descending, on approach, landed), and what the
  plane is flying over ("over Yosemite National Park") from a small list of landmarks.
- **Commentary:** takeoff, start of descent, on final, holding patterns, lead changes, photo
  finish, intercepts at 100 and 25 nm, landings. These show as toasts on the map and go to stdout,
  and to a webhook if you set one.
- **Final race card:** who won, landing times, time in the air, distance flown, top speed and
  highest altitude.
- **Finish replay:** the last minutes again, at speed, built from the logged tracks (above).
- **Smooth motion:** between fixes each plane is dead-reckoned along its last heading at its
  last speed, so it glides instead of jumping every few seconds.
- **Phone layout:** the race panel sits on top, compact cards at the bottom, and the map in between.

<img src="docs/img/mobile.png" width="260" alt="The race on a phone">

## Following real flights

`flights.json`:

```json
{
  "title": "Race to SFO",
  "tz": "America/Los_Angeles",
  "flights": [
    { "callsign": "ABC123", "who": "Alex", "label": "PHX → SFO", "from": "PHX", "to": "SFO", "sched_arr": "15:16" },
    { "callsign": "XYZ789", "who": "Sam",  "label": "IAD → SFO", "from": "IAD", "to": "SFO", "sched_arr": "15:45" }
  ]
}
```

- `callsign` is what the plane broadcasts: usually the ICAO airline code plus the flight number
  (an airline's "AB 123" is often "ABC123" on the air). It is the only field the data sources see.
  It is never sent to the browser or written to a replay.
- `from` / `to` take IATA codes for about 700 North American airports, or
  `{"code": "XXX", "lat": .., "lon": ..}` for anywhere else.
- `sched_arr` (optional) is `HH:MM` in `tz`, today, or a full ISO timestamp. It drives the
  "12 min early" line.
- Any number of flights works; the head-to-head grid gets one column per plane.

```sh
python3 -m skyrace live flights.json --record runs/today      # log every fix
python3 -m skyrace build-replay flights.json runs/today -o race.json
python3 -m skyrace replay race.json                           # play it back
```

A replay can also start from a plane's whole-day trace in adsb.lol's daily
[globe_history archive](https://github.com/adsblol/globe_history_2026): save its
`traces/<xx>/trace_full_<hex>.json` as `<id>.trace.json` (`a`, `b`, ... in config order) in the
record folder. `build-replay` cuts it to the one leg from `from` to `to`, gate to gate, and adds
logged fixes only where the trace has gaps.

**Notifications:** commentary always prints to stdout. Set `SKYRACE_WEBHOOK_URL` to a Discord
webhook (or anything that accepts `{"content": "..."}` / `{"text": "..."}` JSON) to get it in
your chat too.

```sh
SKYRACE_WEBHOOK_URL=https://discord.com/api/webhooks/... python3 -m skyrace live flights.json
```

The server listens on 127.0.0.1 by default. Pass `--host 0.0.0.0` to watch from your phone on the
same network.

## Which flight is my friend on?

```sh
python3 -m skyrace find --from IAD,DCA,BWI --to SFO --arrive 15:45 --tz America/Los_Angeles
```

This takes one snapshot of every aircraft over the route (one OpenSky request) and keeps the
planes that are:

1. within 80 nm of the **great circle** from one of the origin airports to the destination
   (cross-track distance) and somewhere between the two ends (along-track distance),
2. pointing at the destination, within 30°,
3. due in near the time you gave: distance to go ÷ ground speed, plus 6 minutes for the
   approach, within 45 minutes either way.

Then it ranks them by how well they fit. When the agent did this for real, one plane fitted.

## How it works

```
skyrace/
  sources.py    adsb.lol (one query for every aircraft within 250 nm of the destination,
                then per-callsign lookups), OpenSky as a throttled fallback for current positions
  server.py     poll loop, recorder, JSON API (/api/race), static files
  narrator.py   pure "key moment" detection, shared by live mode and the replay builder
  recap.py      the finish replay's data: lead over time, closest pass, thinned tracks
  replay.py     logged fixes + adsb.lol traces → one anonymous, self-contained replay file
  find.py       the great-circle flight matcher
  static/       the map: Leaflet, no build step
```

- **ETA:** distance to go at the current ground speed, plus 6 minutes. It's crude, but for
  the last 20 minutes of the race the projected gap stayed between 42 seconds and four and a half
  minutes, and the real gap was 3 min 19 s.
- **Recorded tracks, not invented ones:** replay files keep every fix as recorded (rounded to 4
  decimal places, about 11 m). Between fixes the page only interpolates where the plane icon sits.
- **Replay timing:** the hours of solo cruise before both planes are up go by in a few seconds, and
  most of the playback is the converging finish.
- **Landing:** ADS-B often never reports "on ground" for a landing, so a fix below 150 ft within
  4 nm of the destination also counts as touchdown. When a recorded track has the transponder's
  own ground report, the replay uses that instead: on a high-pressure day uncorrected altitude
  reads a few hundred feet low, and the fallback fires half a minute early.
- Python standard library only. Run the tests with `python3 -m unittest`.

To re-render the GIF, MP4 and stills in `docs/img/` (needs `ffmpeg` and `uv`):

```sh
uv run --no-project --with playwright python scripts/render_demo.py
```

## Data and credits

- Live positions: [adsb.lol](https://adsb.lol), a free, community-fed ADS-B network. Its data is
  under the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
  The bundled sample race (`skyrace/static/replays/sample-race.json`) is built only from adsb.lol
  data: both whole flights from its daily
  [globe_history archive](https://github.com/adsblol/globe_history_2026), plus a few positions we
  logged live from its API, and is shared under the same licence.
- Fallback live positions and `find`: [The OpenSky Network](https://opensky-network.org), whose
  API is for research and non-commercial use. As OpenSky asks, we cite their paper: Matthias
  Schäfer, Martin Strohmeier, Vincent Lenders, Ivan Martinovic and Matthias Wilhelm. "Bringing Up
  OpenSky: A Large-scale ADS-B Sensor Network for Research". In *Proceedings of the 13th IEEE/ACM
  International Symposium on Information Processing in Sensor Networks (IPSN)*, pages 83-94,
  April 2014.
- Map tiles: © Esri (World Dark Gray Canvas). Map library: [Leaflet](https://leafletjs.com).
- Airport coordinates: [OurAirports](https://ourairports.com/data/) (public domain).

Both data services are free and run by volunteers. The defaults poll every 10 seconds, back off
on HTTP 429, and only fall back to OpenSky at most every 5 minutes. Please keep it that way.

This is a toy for watching friends' flights, not a tool for navigation or safety. Positions can
be late or missing.

## License

Code: [MIT](LICENSE). Sample race data: see Data and credits above.
