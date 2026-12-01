// Shared race maths and the two data sources: live (/api/race) and replay (a recorded race file).
const R = Math.PI / 180, MI = 1.15078, SLACK = 6 * 60;

function nm(a, b) {
  const [la1, lo1, la2, lo2] = [a[0] * R, a[1] * R, b[0] * R, b[1] * R];
  return 3440.065 * 2 * Math.asin(Math.min(1, Math.sqrt(Math.sin((la2 - la1) / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin((lo2 - lo1) / 2) ** 2)));
}
function bearing(a, b) {
  const [la1, lo1, la2, lo2] = [a[0] * R, a[1] * R, b[0] * R, b[1] * R];
  const y = Math.sin(lo2 - lo1) * Math.cos(la2), x = Math.cos(la1) * Math.sin(la2) - Math.sin(la1) * Math.cos(la2) * Math.cos(lo2 - lo1);
  return (Math.atan2(y, x) / R + 360) % 360;
}
function greatCircle(a, b, n = 96) {
  const [la1, lo1, la2, lo2] = [a.lat * R, a.lon * R, b.lat * R, b.lon * R];
  const d = nm([a.lat, a.lon], [b.lat, b.lon]) / 3440.065, pts = [];
  for (let i = 0; i <= n; i++) {
    const f = i / n, A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
    const x = A * Math.cos(la1) * Math.cos(lo1) + B * Math.cos(la2) * Math.cos(lo2);
    const y = A * Math.cos(la1) * Math.sin(lo1) + B * Math.cos(la2) * Math.sin(lo2);
    const z = A * Math.sin(la1) + B * Math.sin(la2);
    pts.push([Math.atan2(z, Math.hypot(x, y)) / R, Math.atan2(y, x) / R]);
  }
  return pts;
}
const toGo = f => f.pos ? nm([f.pos.lat, f.pos.lon], [f.to.lat, f.to.lon]) : null;
function eta(f, now) {
  if (f.landed != null) return f.landed;
  const p = f.pos;
  return p && !p.ground && p.gs > 120 ? now + toGo(f) / p.gs * 3600 + SLACK : null;
}
function flown(trail) {
  let d = 0;
  for (let i = 1; i < trail.length; i++) d += nm(trail[i - 1], trail[i]);
  return d;
}

let PLACES = [];
fetch('places.json').then(r => r.json()).then(p => { PLACES = p; }).catch(() => {});
function below(p) {
  if (!p || p.ground || !PLACES.length) return null;
  let best = null;
  for (const [name, la, lo] of PLACES) { const d = nm([p.lat, p.lon], [la, lo]); if (!best || d < best[0]) best = [d, name]; }
  return best[0] < 12 ? `over ${best[1]}` : best[0] < 45 ? `near ${best[1]}` : null;
}

function liveSource(url = 'api/race') {
  let tz;
  const clock = (t, sec) => new Date(t * 1000).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', ...(sec ? { second: '2-digit' } : {}), timeZone: tz || undefined, timeZoneName: 'short' });
  return {
    live: true,
    async frame() {
      const d = await (await fetch(url, { cache: 'no-store' })).json();
      tz = d.tz;
      return { ...d, clock, live: true };
    },
  };
}

// Replay: wall-clock seconds `w` map onto race time `t` piecewise, so the long solo cruise
// takes a few seconds and the converging finish gets most of the screen time.
async function replaySource(url, total) {
  const race = await (await fetch(url)).json();
  const idx = Object.fromEntries(race.fields.map((k, i) => [k, i]));
  for (const f of race.flights) {
    f.pts = f.points.map(a => Object.fromEntries(race.fields.map(k => [k, k === 'ground' ? !!a[idx[k]] : a[idx[k]]])));
    let gs = 0, alt = 0;
    f.maxes = f.pts.map(p => [gs = Math.max(gs, p.ground ? 0 : p.gs || 0), alt = Math.max(alt, p.alt || 0)]);
  }
  const start = Math.min(...race.flights.map(f => f.pts[0].t)), end = Math.max(...race.flights.map(f => f.pts.at(-1).t));
  const landings = race.flights.map(f => f.landed).filter(x => x != null);
  const bothUp = Math.max(...race.flights.map(f => f.off ?? start));
  const firstDown = landings.length ? Math.min(...landings) : end;
  const lastDown = landings.length === race.flights.length ? Math.max(...landings) : end;
  const B = Math.max(bothUp, firstDown - 30 * 60), C = Math.min(end, lastDown + 4 * 60);
  let knots = [];
  const segs = [[start, Math.max(start, bothUp), .12], [Math.max(start, bothUp), B, .28], [B, C, .6]].filter(([a, b]) => b > a);
  const setTotal = L => {
    const weight = segs.reduce((n, sg) => n + sg[2], 0);
    knots = [[0, start]];
    for (const [, b, share] of segs) knots.push([knots.at(-1)[0] + L * share / weight, b]);
    src.total = L; src.hold = Math.max(3, 0.12 * L);
  };
  const interp = (pairs, x, i, j) => {
    for (let k = 1; k < pairs.length; k++) {
      const [a, b] = [pairs[k - 1], pairs[k]];
      if (x <= b[i] || k === pairs.length - 1) return b[i] === a[i] ? b[j] : a[j] + (b[j] - a[j]) * Math.min(1, Math.max(0, (x - a[i]) / (b[i] - a[i])));
    }
  };
  const fmt = (s, sec) => { s = ((Math.round(s) % 86400) + 86400) % 86400; const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
    return `${(h + 11) % 12 + 1}:${String(m).padStart(2, '0')}${sec ? ':' + String(s % 60).padStart(2, '0') : ''} ${h < 12 ? 'AM' : 'PM'}`; };
  const clock = (t, sec) => `${fmt(race.clock0 + t, sec)} ${race.tz_label || ''}`.trim();

  function at(f, t) {
    const pts = f.pts;
    let lo = 0, hi = pts.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (pts[m].t <= t) lo = m + 1; else hi = m; }
    if (lo === 0) return { pos: null, trail: [], max: [0, 0] };
    const a = pts[lo - 1], b = pts[lo];
    let pos = { ...a };
    if (b) {
      const k = (t - a.t) / (b.t - a.t);
      for (const key of ['lat', 'lon', 'alt', 'gs', 'rate']) if (a[key] != null && b[key] != null) pos[key] = a[key] + (b[key] - a[key]) * k;
      if (a.lat !== b.lat || a.lon !== b.lon) pos.track = bearing([a.lat, a.lon], [b.lat, b.lon]);
    }
    pos.t = t;
    const trail = pts.slice(0, lo).map(p => [p.lat, p.lon]);
    trail.push([pos.lat, pos.lon]);
    return { pos, trail, max: f.maxes[lo - 1] };
  }

  const src = {
    live: false, race, start, end: C,
    timeAt: w => interp(knots, w, 0, 1),
    wallAt: t => interp(knots, t, 1, 0),
    setTotal,
    frame(w) {
      const t = src.timeAt(w);
      return {
        now: t, title: race.title, clock, live: false, attribution: race.attribution,
        events: race.events.filter(e => e[0] <= t),
        flights: race.flights.map(f => {
          const s = at(f, t);
          return { id: f.id, who: f.who, label: f.label, color: f.color, from: f.from, to: f.to, sched_arr: f.sched_arr,
            off: f.off != null && f.off <= t ? f.off : null, landed: f.landed != null && f.landed <= t ? f.landed : null,
            pos: s.pos, trail: s.trail, max_gs: s.max[0], max_alt: s.max[1] };
        }),
      };
    },
  };
  setTotal(total);
  return src;
}
