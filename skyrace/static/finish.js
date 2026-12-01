// The finish replay: the last minutes of the race redrawn on the map at ~100x, with callouts
// (lead peaks, closing in, close pass), touchdown flashes, live mini-cards and a "WINS by" outro.
const Finish = (() => {
  const I0 = 1200, RUN = 12500, OUT = I0 + RUN, END = OUT + 5000;
  const st = { R: null, flights: null, clock: null, title: '', raf: null, fit: false, onclose: null };
  const el = () => document.getElementById('finish'), cv = () => document.getElementById('finishc');
  const ease = x => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
  const rng = i => { const x = Math.sin(i * 12.9898) * 43758.5453; return x - Math.floor(x); };
  const F = w => `${w} ui-sans-serif,-apple-system,Inter,"Segoe UI",sans-serif`;
  const mss = sec => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}`;

  function interp(tr, T) {
    if (!tr.length) return null;
    if (T <= tr[0][0]) return tr[0];
    for (let i = 1; i < tr.length; i++) if (tr[i][0] >= T) {
      const a = tr[i - 1], b = tr[i], k = (T - a[0]) / (b[0] - a[0]);
      return [T, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, a[3] + (b[3] - a[3]) * k, a[4] + (b[4] - a[4]) * k, b[5]];
    }
    return tr.at(-1);
  }

  function callouts() {
    const { R } = st, W = st.flights[R.winner], U = st.flights[R.runner], la = R.landed[R.winner], lb = R.landed[R.runner];
    const ev = [], pre = R.gap.filter(g => g[0] < la);
    if (pre.length) {
      const hi = pre.reduce((a, b) => b[1] > a[1] ? b : a), lo = pre.reduce((a, b) => b[1] < a[1] ? b : a);
      if (hi[1] > 0) ev.push({ T: hi[0], big: `${W.who.toUpperCase()} PULLS AHEAD`, small: `lead ${hi[1].toFixed(1)} min`, col: W.color });
      if (lo !== hi) ev.push(lo[1] < 0
        ? { T: lo[0], big: `${U.who.toUpperCase()} TAKES THE LEAD`, small: `ahead by ${mss(-lo[1] * 60)}`, col: U.color }
        : { T: lo[0], big: `${U.who.toUpperCase()} CLOSING IN!`, small: `gap down to ${lo[1] < 1 ? Math.round(lo[1] * 60) + ' seconds' : mss(lo[1] * 60)}`, col: U.color });
    }
    if (R.closest) ev.push({ T: R.closest.t, big: 'CLOSE PASS', small: `${Math.round(R.closest.nm * MI)} miles apart`, col: '#e2e8f0' });
    ev.push({ T: la, big: `TOUCHDOWN ${W.who.toUpperCase()}`, small: 'first wheels on the runway', col: W.color, flash: true });
    if (lb != null) ev.push({ T: lb, big: `${U.who.toUpperCase()} LANDS`, small: `+${mss(lb - la)} behind`, col: U.color, flash: true });
    ev.sort((a, b) => a.T - b.T);
    const minGap = (R.end - R.start) * 1700 / RUN;
    for (let i = 1; i < ev.length; i++) if (ev[i].T - ev[i - 1].T < minGap) ev[i].T = ev[i - 1].T + minGap;
    return ev;
  }

  function open(fr, R) {
    Object.assign(st, { R, clock: fr.clock, title: fr.title, fit: false,
      flights: Object.fromEntries(fr.flights.map(f => [f.id, { who: f.who, color: f.color }])) });
    document.body.classList.add('finishing');
    el().style.display = 'block';
    const c = cv(); c.width = el().clientWidth * devicePixelRatio; c.height = el().clientHeight * devicePixelRatio;
  }

  function close() {
    cancelAnimationFrame(st.raf);
    el().style.display = 'none';
    document.body.classList.remove('finishing');
    const cb = st.onclose; st.onclose = null;
    if (cb) cb();
  }

  function play(fr, R, onclose) {
    open(fr, R);
    st.onclose = onclose;
    const t0 = performance.now();
    const step = () => { const t = performance.now() - t0; draw(t); if (t < END) st.raf = requestAnimationFrame(step); };
    step();
    el().onclick = close;
  }

  function draw(t) {
    const { R } = st, c = cv(), g = c.getContext('2d'), W = c.width, H = c.height, dpr = W / c.clientWidth;
    const s = Math.min(W / 1440, H / 900) * (W < H ? 1.7 : 1);
    const ids = [R.winner, R.runner], tracks = ids.map(id => R.tracks[id] || []), who = ids.map(id => st.flights[id]);
    g.clearRect(0, 0, W, H);
    if (!tracks[0].length || !tracks[1].length) return;
    if (!st.fit) {
      st.fit = true;
      const pts = tracks.flat().map(p => [p[1], p[2]]).concat([R.to]);
      map.fitBounds(pts, { paddingTopLeft: [60, 170], paddingBottomRight: [60, 170], animate: false });
    }
    const tA = R.start, tB = R.end, T = tA + Math.min(1, Math.max(0, (t - I0) / RUN)) * (tB - tA);
    const landedAt = ids.map(id => R.landed[id]);
    const P = (lat, lon) => { const q = map.latLngToContainerPoint([lat, lon]); return [q.x * dpr, q.y * dpr]; };
    const ev = callouts(), realT = e => I0 + (e.T - tA) / (tB - tA) * RUN;
    let shake = 0;
    for (const e of ev) if (e.flash) { const d = t - realT(e); if (d > 0 && d < 500) shake = Math.max(shake, (1 - d / 500) * 14 * s); }
    g.save(); g.translate(shake * Math.sin(t / 17), shake * Math.cos(t / 23));
    g.fillStyle = 'rgba(4,7,16,.45)'; g.fillRect(-50, -50, W + 100, H + 100);
    const [sx, sy] = P(R.to[0], R.to[1]), pulse = (t % 1000) / 1000;
    g.strokeStyle = `rgba(251,191,36,${1 - pulse})`; g.lineWidth = 3 * s; g.beginPath(); g.arc(sx, sy, (10 + 40 * pulse) * s, 0, 7); g.stroke();
    g.fillStyle = '#fbbf24'; g.font = F(`900 ${22 * s}px`); g.textAlign = 'left'; g.fillText(R.to_code, sx + 14 * s, sy - 10 * s);
    const now = tracks.map((tr, i) => {
      const col = who[i].color, pts = tr.filter(p => p[0] <= T).map(p => P(p[1], p[2])), cur = interp(tr, T);
      if (cur) pts.push(P(cur[1], cur[2]));
      g.save(); g.strokeStyle = col; g.lineWidth = 5 * s; g.shadowColor = col; g.shadowBlur = 18 * s; g.lineCap = 'round'; g.lineJoin = 'round';
      g.beginPath(); pts.forEach((p, j) => j ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.stroke(); g.restore();
      if (!cur) return null;
      const [x, y] = P(cur[1], cur[2]), down = landedAt[i] != null && T >= landedAt[i];
      g.save(); g.translate(x, y); g.rotate((cur[5] || 0) * Math.PI / 180);
      g.shadowColor = col; g.shadowBlur = 30 * s; g.fillStyle = down ? '#fff' : col;
      g.beginPath(); g.moveTo(0, -18 * s); g.lineTo(12 * s, 14 * s); g.lineTo(0, 8 * s); g.lineTo(-12 * s, 14 * s); g.closePath(); g.fill(); g.restore();
      g.fillStyle = col; g.font = F(`900 ${18 * s}px`); g.textAlign = 'left'; g.fillText(who[i].who, x + 18 * s, y + 6 * s);
      return cur;
    });
    g.restore();
    if (t > 300) header(g, t, s, W, T, tA, tB, landedAt);
    if (t > I0 && t < OUT + 600) cards(g, s, W, H, now, who, landedAt, T);
    for (const e of ev) {
      const d = t - realT(e); if (d < 0 || d > 1700 || t > OUT) continue;
      if (e.flash && d < 350) { g.fillStyle = `rgba(255,255,255,${0.7 * (1 - d / 350)})`; g.fillRect(0, 0, W, H); }
      const k = Math.min(1, d / 180), out = d > 1300 ? 1 - (d - 1300) / 400 : 1, sc = 1 + 0.35 * (1 - k) + 0.04 * Math.sin(d / 60);
      g.save(); g.globalAlpha = out; g.translate(W / 2, H * 0.42); g.scale(sc, sc); g.rotate(-0.04); g.textAlign = 'center';
      g.font = F(`900 ${64 * s}px`); g.lineWidth = 10 * s; g.strokeStyle = 'rgba(0,0,0,.7)'; g.strokeText(e.big, 0, 0);
      g.fillStyle = e.col; g.shadowColor = e.col; g.shadowBlur = 30 * s; g.fillText(e.big, 0, 0); g.shadowBlur = 0;
      g.font = F(`800 ${24 * s}px`); g.fillStyle = '#f8fafc'; g.strokeText(e.small, 0, 44 * s); g.fillText(e.small, 0, 44 * s); g.restore();
    }
    if (t > OUT) outro(g, t - OUT, s, W, H, who, landedAt);
  }

  function header(g, t, s, W, T, tA, tB, landedAt) {
    const { R } = st, k = ease((t - 300) / 500);
    g.save(); g.globalAlpha = k; g.textAlign = 'center';
    g.font = F(`900 ${16 * s}px`); g.fillStyle = '#fbbf24'; g.fillText(`🏁 ${st.title.toUpperCase()} · THE FINISH`, W / 2, 40 * s);
    g.font = F(`900 ${44 * s}px`); g.fillStyle = '#f8fafc'; g.fillText(st.clock(T, true), W / 2, 88 * s);
    g.font = F(`700 ${13 * s}px`); g.fillStyle = '#94a3b8'; g.fillText(`${Math.round((tB - tA) / (RUN / 1000))}× speed`, W / 2, 108 * s);
    const gp = interp(R.gap.map(x => [x[0], x[1], 0, 0, 0, 0]), T);
    if (gp && t < OUT && T < landedAt[0]) {
      const lead = gp[1], i = lead >= 0 ? 0 : 1, f = st.flights[[R.winner, R.runner][i]];
      g.font = F(`900 ${24 * s}px`); g.fillStyle = f.color; g.fillText(`${f.who} leads by ${mss(Math.abs(lead) * 60)}`, W / 2, 146 * s);
    }
    g.restore();
  }

  function cards(g, s, W, H, now, who, landedAt, T) {
    now.forEach((cur, i) => {
      if (!cur) return;
      const col = who[i].color, w = 250 * s, hgt = 120 * s, x = i ? W - w - 24 * s : 24 * s, y = H - hgt - 24 * s;
      const left = nm([cur[1], cur[2]], st.R.to) * MI, down = landedAt[i] != null && T >= landedAt[i];
      g.fillStyle = 'rgba(10,15,30,.9)'; g.strokeStyle = col; g.lineWidth = 3 * s; g.beginPath(); g.roundRect(x, y, w, hgt, 14 * s); g.fill(); g.stroke();
      g.textAlign = 'left'; g.fillStyle = col; g.font = F(`900 ${22 * s}px`); g.fillText(who[i].who, x + 16 * s, y + 32 * s);
      g.textAlign = 'right'; g.font = F(`800 ${14 * s}px`); g.fillStyle = down ? '#22c55e' : '#94a3b8'; g.fillText(down ? 'LANDED' : 'INBOUND', x + w - 16 * s, y + 30 * s);
      g.textAlign = 'left'; g.fillStyle = '#f8fafc'; g.font = F(`900 ${26 * s}px`); g.fillText(down ? 'Down' : `${Math.round(left)} mi`, x + 16 * s, y + 72 * s);
      g.font = F(`700 ${14 * s}px`); g.fillStyle = '#cbd5e1';
      g.fillText(`${Math.max(0, Math.round(cur[3] / 100) * 100).toLocaleString('en-US')} ft · ${Math.round(cur[4] * MI)} mph`, x + 16 * s, y + 100 * s);
      const bw = w - 32 * s, frac = Math.max(0, Math.min(1, 1 - left / 120));
      g.fillStyle = 'rgba(148,163,184,.2)'; g.fillRect(x + 16 * s, y + hgt - 12 * s, bw, 5 * s);
      g.fillStyle = col; g.fillRect(x + 16 * s, y + hgt - 12 * s, bw * (down ? 1 : frac), 5 * s);
    });
  }

  function outro(g, u, s, W, H, who, landedAt) {
    const { R } = st, k = ease(u / 500), col = who[0].color;
    g.fillStyle = `rgba(4,7,16,${0.75 * k})`; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 90; i++) {
      const a = rng(i) * 6.283, v = (200 + 700 * rng(i + 7)) * s, tt = u / 1000;
      g.fillStyle = [col, '#fbbf24', '#fff'][i % 3]; g.globalAlpha = Math.max(0, 1 - tt / 2.5);
      g.fillRect(W / 2 + Math.cos(a) * v * tt, H * 0.36 + Math.sin(a) * v * tt + 500 * s * tt * tt, 6 * s, 6 * s);
    }
    g.globalAlpha = 1;
    const pop = 1 + 0.4 * Math.max(0, 1 - u / 350);
    g.save(); g.translate(W / 2, H * 0.36); g.scale(pop, pop); g.textAlign = 'center'; g.globalAlpha = k;
    g.font = F(`900 ${110 * s}px`); g.fillStyle = col; g.shadowColor = col; g.shadowBlur = (40 + 20 * Math.sin(u / 150)) * s;
    g.fillText(`${who[0].who.toUpperCase()} WINS`, 0, 0); g.shadowBlur = 0;
    if (landedAt[1] != null) { g.font = F(`900 ${40 * s}px`); g.fillStyle = '#fbbf24'; g.fillText(`by ${mss(landedAt[1] - landedAt[0])}`, 0, 62 * s); }
    g.restore();
    if (u > 700) {
      const kk = ease((u - 700) / 500), pre = R.gap.filter(x => x[0] < landedAt[0]);
      const lo = pre.length ? pre.reduce((a, b) => b[1] < a[1] ? b : a) : null;
      const tiles = [
        ['CLOSEST CALL', lo ? (lo[1] < 1 ? `${Math.round(lo[1] * 60)} s` : mss(lo[1] * 60)) : '—', '#fbbf24'],
        ['CLOSEST IN THE AIR', R.closest ? `${Math.round(R.closest.nm * MI)} mi` : '—', '#fbbf24'],
        [`${who[0].who.toUpperCase()} TOP SPEED`, `${Math.round(R.max_gs[R.winner] * MI)} mph`, who[0].color],
        [`${who[1].who.toUpperCase()} TOP SPEED`, `${Math.round(R.max_gs[R.runner] * MI)} mph`, who[1].color]];
      const tw = Math.min(240 * s, (W * 0.92 - 3 * 14 * s) / 4), x0 = W / 2 - (tw * 4 + 14 * s * 3) / 2;
      g.globalAlpha = kk;
      tiles.forEach(([lab, val, edge], i) => {
        const x = x0 + i * (tw + 14 * s), y = H * 0.58 + (1 - kk) * 40 * s;
        g.fillStyle = 'rgba(15,23,42,.95)'; g.strokeStyle = edge; g.lineWidth = 3 * s;
        g.beginPath(); g.roundRect(x, y, tw, 100 * s, 14 * s); g.fill(); g.stroke(); g.textAlign = 'center';
        g.fillStyle = '#94a3b8'; g.font = F(`800 ${12 * s}px`); g.fillText(lab, x + tw / 2, y + 30 * s);
        g.fillStyle = '#f8fafc'; g.font = F(`900 ${32 * s}px`); g.fillText(val, x + tw / 2, y + 74 * s);
      });
      g.globalAlpha = 1;
    }
  }

  return { play, open, draw, close, total: END, active: () => el().style.display === 'block' };
})();
