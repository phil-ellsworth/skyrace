// Map, camera and the main loop. ?replay=<file> plays a recorded race; otherwise follows /api/race live.
// ?render=1 hides controls and exposes window.skyrace.seek(wallSeconds) for frame capture.
const q = new URLSearchParams(location.search);
const RENDER = q.has('render'), MOBILE = () => window.innerWidth <= 800;
if (RENDER) document.body.classList.add('render');

const map = L.map('map', { zoomControl: false, zoomSnap: 0.25, fadeAnimation: !RENDER, zoomAnimation: !RENDER });
const tiles = [
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
    { attribution: 'Tiles © Esri · ADS-B: <a href="https://adsb.lol">adsb.lol</a> (ODbL), <a href="https://opensky-network.org">OpenSky Network</a>', maxZoom: 12 }),
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}', { maxZoom: 12, opacity: .7 }),
].map(t => t.addTo(map));
map.fitBounds([[25, -125], [49, -67]]);

const layers = {};
let view = -1;

function camera(fr) {
  const fs = fr.flights, near = r => fs.every(f => f.landed != null || (f.pos && toGo(f) < r));
  const stage = near(80) ? 2 : near(420) ? 1 : 0;
  if (stage === view) return;
  view = stage;
  const pts = stage === 0
    ? fs.flatMap(f => [[f.from.lat, f.from.lon], [f.to.lat, f.to.lon]])
    : fs.flatMap(f => [[f.to.lat, f.to.lon], ...(f.pos ? [[f.pos.lat, f.pos.lon]] : [])]);
  const opts = { paddingTopLeft: MOBILE() ? [20, 300] : [400, 60], paddingBottomRight: MOBILE() ? [20, 220] : [420, 40], maxZoom: stage === 2 ? 9.5 : 7.5 };
  if (stage > 0) pts.push(...pts.map(([la, lo]) => [la + (stage === 2 ? .25 : 1), lo + (stage === 2 ? .3 : 1.2)]), ...pts.map(([la, lo]) => [la - (stage === 2 ? .25 : 1), lo - (stage === 2 ? .3 : 1.2)]));
  if (RENDER || !fr.live && view === 0) map.fitBounds(pts, { ...opts, animate: false });
  else map.flyToBounds(pts, { ...opts, duration: 1.5 });
}

function drawMap(fr) {
  for (const f of fr.flights) {
    if (!layers[f.id]) {
      layers[f.id] = {
        route: L.polyline(greatCircle(f.from, f.to), { color: f.color, weight: 1.5, opacity: .45, dashArray: '4 6' }).addTo(map),
        trail: L.polyline([], { color: f.color, weight: 3, opacity: .9 }).addTo(map),
        plane: L.marker([0, 0], { icon: L.divIcon({ className: 'plane-icon', html: '', iconSize: [30, 30] }) })
          .bindTooltip(esc(f.who), { permanent: true, direction: 'right', offset: [14, 0], className: 'tag' }),
      };
      for (const a of [f.from, f.to]) {
        L.marker([a.lat, a.lon], { interactive: false, icon: L.divIcon({ className: 'apt', iconSize: [0, 0],
          html: `<div style="width:8px;height:8px;border-radius:50%;background:#e2e8f0;margin:-4px 0 0 -4px"></div><div style="margin:-14px 0 0 8px">${a.code}</div>` }) }).addTo(map);
      }
    }
    const ly = layers[f.id], p = f.pos;
    ly.trail.setLatLngs(f.trail);
    if (!p) { ly.plane.remove(); continue; }
    ly.plane.setLatLng([p.lat, p.lon]).setIcon(L.divIcon({ className: 'plane-icon', iconSize: [30, 30], iconAnchor: [15, 15],
      html: `<div style="transform:rotate(${p.track || 0}deg)">${PLANE(f.color)}</div>` }));
    if (!map.hasLayer(ly.plane)) ly.plane.addTo(map);
  }
}

function paint(fr, badge, toasts) {
  const etas = Object.fromEntries(fr.flights.map(f => [f.id, eta(f, fr.now)]));
  drawMap(fr);
  camera(fr);
  document.getElementById('cards').innerHTML = cardsHTML(fr, etas);
  document.getElementById('raceinner').innerHTML = raceHTML(fr, etas, badge);
  document.getElementById('finishbtn').hidden = !fr.flights.some(f => f.landed != null);
  document.getElementById('toasts').innerHTML = toastsHTML(toasts);
  const done = fr.flights.every(f => f.landed != null) && fr.now - Math.max(...fr.flights.map(f => f.landed)) > 30;
  const card = document.getElementById('card');
  if (done || q.has('card')) { document.getElementById('cardbox').innerHTML = finalHTML(fr); card.style.display = 'flex'; }
  else card.style.display = 'none';
}

let replayFinish = () => {};
for (const id of ['finishbtn', 'cardfinish']) document.getElementById(id).onclick = () => replayFinish();

async function runReplay(url) {
  const src = await replaySource(url, Number(q.get('dur')) || 60);
  document.getElementById('mode').textContent = '· Replay';
  document.getElementById('dot').classList.add('replay');
  const TOAST_WALL = () => Math.max(2.4, src.total / 12);
  const frameAt = w => {
    const fr = src.frame(Math.min(w, src.total));
    const shown = fr.events.filter(e => w - src.wallAt(e[0]) < TOAST_WALL()).slice(-3).map(e => e[1]);
    paint(fr, 'REPLAY', shown);
    document.getElementById('upd').textContent = `Replay · ${fr.clock(fr.now)}`;
    const scrub = document.getElementById('scrub');
    if (document.activeElement !== scrub) scrub.value = Math.round(1000 * Math.min(1, w / src.total));
    return fr;
  };
  const endFrame = () => src.frame(src.total + src.hold);
  window.skyrace = { total: () => src.total + src.hold, seek: w => frameAt(w), busy: () => tiles.some(t => t.isLoading()),
    events: () => src.race.events.map(e => [src.wallAt(e[0]), e[1]]),
    finishTotal: () => Finish.total,
    finish: ms => { if (!Finish.active()) { const fr = endFrame(); paint(fr, 'REPLAY', []); Finish.open(fr, src.race.recap); } Finish.draw(ms); } };
  if (RENDER) return;

  const controls = document.getElementById('controls'), play = document.getElementById('play');
  controls.style.display = 'flex';
  let w = Number(q.get('at')) || 0, playing = !q.has('paused'), last = performance.now();
  const speed = document.getElementById('speed');
  speed.value = String(src.total);
  speed.onchange = () => { const k = w / src.total; src.setTotal(Number(speed.value)); w = k * src.total; };
  play.onclick = () => { if (w >= src.total + src.hold) w = 0, view = -1; playing = !playing; };
  document.getElementById('scrub').oninput = e => { w = e.target.value / 1000 * src.total; view = -1; frameAt(w); };
  replayFinish = () => {
    if (!src.race.recap) return;
    const was = playing; playing = false;
    Finish.play(endFrame(), src.race.recap, () => { view = -1; playing = was; last = performance.now(); });
  };
  (function loop(now) {
    if (playing && !Finish.active()) w = Math.min(src.total + src.hold, w + (now - last) / 1000);
    last = now;
    if (playing && w >= src.total + src.hold) playing = false;
    play.textContent = playing ? '❚❚' : '▶';
    frameAt(w);
    setTimeout(() => requestAnimationFrame(loop), 50);
  })(performance.now());
}

async function runLive() {
  const src = liveSource();
  let fr = null, seen = null;
  const shown = [];
  async function poll() {
    try {
      fr = await src.frame();
      for (const [t, text] of fr.events) if (seen != null && t > seen) shown.push([Date.now(), text]);
      seen = Math.max(seen ?? 0, ...fr.events.map(e => e[0]), fr.now - 1);
      tick();
    } catch (e) { document.getElementById('upd').textContent = 'reconnecting…'; }
  }
  function tick() {
    if (!fr) return;
    const live = shown.filter(s => Date.now() - s[0] < 10000).slice(-3).map(s => s[1]);
    const age = Math.max(0, ...fr.flights.filter(f => f.pos).map(f => Math.round(Date.now() / 1000 - f.pos.t)));
    paint({ ...fr, now: Date.now() / 1000 }, `LIVE · ${age}s`, live);
    document.getElementById('upd').textContent = `Live · updated ${fr.clock(fr.now, true)} · data ${age}s old`;
    deadReckon();
  }
  // Between fixes, slide each plane along its last heading at its last speed.
  function deadReckon() {
    for (const f of fr.flights) {
      const p = f.pos, ly = layers[f.id], age = Date.now() / 1000 - (p ? p.t : 0);
      if (!p || p.ground || !ly || !p.gs || age > 90) continue;
      const d = p.gs * age / 3600 / 60;
      ly.plane.setLatLng([p.lat + d * Math.cos((p.track || 0) * R), p.lon + d * Math.sin((p.track || 0) * R) / Math.cos(p.lat * R)]);
    }
  }
  replayFinish = async () => {
    const recap = await (await fetch('api/recap', { cache: 'no-store' })).json();
    if (recap) Finish.play(fr, recap, () => { view = -1; });
  };
  // Once everyone is down, play the finish replay once (per race, per browser).
  const finishCheck = () => {
    if (!fr || Finish.active() || !fr.flights.every(f => f.landed != null)) return;
    const last = Math.max(...fr.flights.map(f => f.landed)), key = `skyrace-finish-${Math.round(last)}`;
    if (!localStorage.getItem(key) && Date.now() / 1000 - last < 3600) { localStorage.setItem(key, '1'); replayFinish(); }
  };
  poll();
  setInterval(poll, 5000);
  setInterval(finishCheck, 5000);
  setInterval(tick, 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
}

q.get('replay') ? runReplay(q.get('replay')) : runLive();
