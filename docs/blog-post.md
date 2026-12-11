# I raced my friend's flight from inside my own

*How a travel-day request to my AI agent turned into a live race map, built mostly from the plane.*

![Both planes at cruise, with Phoenix 8 minutes ahead](img/still-1-lead.png)

I had a flight from Phoenix to San Francisco one afternoon. A friend was flying into SFO the same
afternoon, from Washington Dulles. I'd planned to game the whole flight, but my Steam Deck ran out
of battery and my 20 W charger couldn't keep up with it. So I spent the flight on my phone,
vibe-coding with my AI agent instead.

That morning, from my phone, I asked my AI agent over Discord to build me "a FlightAware
alternative". I wanted something that would tell me in chat when my plane took off and landed. Within the
hour a small watcher script was polling a free ADS-B feed and posting my flight's status.

Its first run had a bug. We tested it on a random flight out of Phoenix. After it saw the plane at
the gate it missed one poll, dropped back to its slow pace, and slept through the taxi and
takeoff. The first fix it got was at 11,000 feet, and it reported that as the takeoff time. The
fix was to poll faster near departure and to work the takeoff time back from the climb rate.

## "Which flight is my friend on?"

Mid-flight I asked: *"my friend is flying DC to SFO, which flight are they on?"*

I didn't have a flight number. The agent didn't use a schedule API or a flight-plan service,
only the same free ADS-B data: a snapshot of every aircraft in the sky with its position, speed
and heading. The question became geometry.

DC has three airports: Dulles, Reagan National and Baltimore/Washington. For each one, draw the
great circle to SFO, the shortest path over the Earth, which is roughly what an airliner flies.
Then keep only the planes that:

- are within about 80 nautical miles of one of those lines (the cross-track distance),
- are somewhere between the two ends, not past either one (the along-track distance),
- are pointed at SFO, within 30 degrees,
- would land near the time my friend had given me, at their current ground speed.

The cross-track distance is one line of spherical trigonometry:

```python
xt = asin(sin(d13) * sin(theta13 - theta12)) * EARTH_RADIUS_NM
```

`d13` is the angular distance from the origin to the plane. `theta13` and `theta12` are the
bearings from the origin to the plane and to the destination.

One plane passed all four tests. My friend confirmed it was the right one. That matcher is in
the repo as `skyrace find`.

## A map, then a race

I asked for a live map of both planes, and the agent built one: a small Python server polling
the ADS-B data, a Leaflet page with both routes as dashed great circles, and a trail behind each
plane.

Then it turned into a race. Both planes were going to SFO, and my friend had left more than
three hours before me, so we were going to land close together. Over the next half hour, from my
seat, I kept asking for one more thing, and each one was a small commit:

- A race panel with a countdown to each plane's estimated arrival and a crown for the leader.
  The first version compared "share of trip done", which means nothing when one trip is four
  times longer.
- Head-to-head stats: speed, altitude and miles to SFO, in mph rather than knots.
- "Over Yosemite National Park": the nearest landmark from a list of about 60.
- Intercept alerts when the two planes got within 100 and then 25 nautical miles of each other.
- A layout for my phone, since that's where I was watching it.
- A narrator that posted a screenshot and one line to the chat on each key moment: descent,
  final approach, lead change, photo finish.
- A final race card for when we were both down.

![Both planes on descent into the Bay Area](img/still-2-descent.png)

The estimate is crude. It's distance to go divided by current ground speed, plus six minutes for
the approach. It jumps around in the climb, which is why the narrator waits until both planes
are at cruise before it calls a leader. But it settled
down. For the last 20 minutes it called a photo finish, with the gap moving between 42 seconds and
four and a half minutes. The real gap was 3 minutes 19 seconds.

![The intercept alert as the two routes converge](img/still-3-intercept.png)

## The bumps

Free data was the whole point, and also most of the trouble.

**Rate limits.** OpenSky, the other free source we were polling, started
returning HTTP 429 in the afternoon. The fix was to ask less. Instead of one lookup per plane, the
server makes one adsb.lol query for every aircraft within 250 nautical miles of SFO and picks our
two out of it. OpenSky is now a fallback, used at most once every five minutes.

**Map tiles.** The tile provider we started with began requiring an API key partway through the
day. We switched to Esri's dark gray canvas.

**A blocked host.** One data host that would have given us richer history blocked automated
clients outright. We left it alone.

**Jumping planes.** With a fix every 8 to 20 seconds, the planes jumped instead of moving. Dead
reckoning fixed that: between fixes the page moves each plane along its last heading at its
last ground speed.

**The landings that didn't count.** The planes didn't say "on the ground" when they landed.
My plane's fix showed it at -75 feet and 155 knots and still said "airborne", so any fix below
150 feet within four miles of the destination now counts as a touchdown. On a normal approach a
plane is still about 1,300 feet up at four miles. The full flight data from adsb.lol's daily
archive later showed the catch. It was a high-pressure day, so the uncorrected altimeter read
about 300 feet low: that -75 foot fix was really about 100 feet up, 16 seconds before the wheels
touched. The transponders said "ground" about 15 seconds after touchdown, so when a recorded
track has that report, the replay goes by it.

## The finish

![First one down](img/still-4-landed.png)

I landed first, at 3:06 PM. My friend touched down at 3:09 PM, after 5 hours 24 minutes in
the air to my 1 hour 44. My friend had left Dulles three and a half hours before I
left Phoenix and still lost by three minutes. I'm counting it.

![The final race card](img/still-5-final.png)

Then I asked for one more thing: a replay of the finish, built to watch again. The first
version was a loot box with a chest, coins and reward cards. It was too much like a game, so it
became a recap instead. It redraws the last half hour of both real tracks at about 140× speed,
with the projected lead ticking down, a callout when the gap was smallest (42 seconds,
projected), a flash on each touchdown, and the margin at the end.

![The finish replay](img/finish.gif)

## The repo

I asked the agent to turn the map into something anyone can run, so it's on GitHub as
**skyrace**. It's Python standard library only, with no API keys:

```sh
python3 -m skyrace demo                    # replay this race
python3 -m skyrace live flights.json       # race your own flights
python3 -m skyrace find --from IAD,DCA,BWI --to SFO --arrive 15:45 --tz America/Los_Angeles
```

The replay you see above is real data from that afternoon, with names and flight numbers taken
out. It covers both whole flights, gate to gate, from adsb.lol's daily
archive. The planes are named after the airports they
left from. Commentary can go to a Discord webhook, and the page works on a phone.

What surprised me most was how little it needed. There was no flight-data subscription and no
airline API. It used a free community ADS-B feed, some spherical trigonometry, and an agent that
kept up with ideas typed on a phone over in-flight Wi-Fi.

---

*Position data in the images: [adsb.lol](https://adsb.lol) (ODbL 1.0). Map tiles © Esri.*
