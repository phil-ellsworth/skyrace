// Rendering: flight cards, the race panel, the final race card and toasts. Pure functions of a frame.
const PLANE = (c, s = 30) => `<svg viewBox="0 0 24 24" width="${s}" height="${s}"><path fill="${c}" stroke="#0b1020" stroke-width=".8" d="M12 1.5c.9 0 1.5 1.2 1.5 2.6v5.2l8 4.6v2.2l-8-2.4v4.6l2.4 1.8v1.7L12 20.8l-3.9 1v-1.7l2.4-1.8v-4.6l-8 2.4v-2.2l8-4.6V4.1c0-1.4.6-2.6 1.5-2.6z"/></svg>`;
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const mi = x => Math.round(x * MI).toLocaleString('en-US');

function phase(f) {
  const p = f.pos;
  if (!p) return f.off == null ? `Waiting at ${f.from.code}` : 'Waiting for signal';
  const left = toGo(f), fromO = nm([p.lat, p.lon], [f.from.lat, f.from.lon]);
  if (f.landed != null) return `Landed at ${f.to.code}`;
  if (p.ground) return left < 6 ? `Landed at ${f.to.code}` : fromO < 6 ? `Taxiing at ${f.from.code}` : 'On the ground';
  if ((p.rate || 0) < -500) return left < 40 ? 'On approach' : 'Descending';
  if ((p.rate || 0) > 500) return 'Climbing';
  return 'Cruising';
}

function cardsHTML(fr, etas) {
  const out = fr.flights.map(f => {
    const p = f.pos, left = toGo(f), total = nm([f.from.lat, f.from.lon], [f.to.lat, f.to.lon]);
    const pct = left == null ? 0 : Math.max(0, Math.min(100, 100 * (1 - left / total)));
    const e = etas[f.id], delta = e != null && f.sched_arr != null ? Math.round((e - f.sched_arr) / 60) : null;
    const alt = p ? (p.ground ? 'GND' : Math.round((p.alt || 0) / 100) * 100 >= 18000 ? 'FL' + String(Math.round(p.alt / 100)).padStart(3, '0') : (Math.round((p.alt || 0) / 100) * 100).toLocaleString('en-US') + ' ft') : '—';
    const where = below(p);
    return `<div class="card panel" style="border-left:4px solid ${f.color}">
      <div class="row"><div class="fl">${esc(f.label)}</div><span class="who" style="background:${f.color}">${esc(f.who)}</span></div>
      <div class="route"><div class="code">${f.from.code}</div>
        <div class="bar"><div class="fill" style="width:${pct}%;background:${f.color}"></div><div class="pl" style="left:${pct}%">${PLANE(f.color, 28)}</div></div>
        <div class="code">${f.to.code}</div></div>
      <div class="status">${phase(f)}${where ? ` <span>· 📍 ${esc(where)}</span>` : ''}</div>
      <div class="grid">
        <div class="stat"><small>Altitude</small><b>${alt}</b></div>
        <div class="stat"><small>Speed</small><b>${p && p.gs ? Math.round(p.gs * MI) + ' mph' : '—'}</b></div>
        <div class="stat"><small>To go</small><b>${left != null ? mi(left) + ' mi' : '—'}</b></div>
      </div>
      <div class="eta">${e ? (f.landed != null ? 'Landed ' : 'Est. arrival ') + '<b>' + fr.clock(e) + '</b>' : 'Est. arrival —'}
        ${delta != null ? ` · <span class="${delta <= 0 ? 'early' : 'late'}">${Math.abs(delta)} min ${delta <= 0 ? 'early' : 'late'}</span>` : ''}</div>
    </div>`;
  });
  const known = fr.flights.filter(f => etas[f.id]).sort((a, b) => etas[a.id] - etas[b.id]);
  const dests = new Set(fr.flights.map(f => f.to.code));
  if (known.length === fr.flights.length && dests.size === 1) {
    const gap = Math.round((etas[known[1].id] - etas[known[0].id]) / 60);
    out.push(`<div class="card panel" id="meet">🤝 Everyone into <b>${[...dests][0]}</b><br>${esc(known[0].who)} gets there first, <b>${gap} min</b> ahead</div>`);
  }
  return out.join('');
}

function countdown(s) {
  if (s <= 0) return 'LANDED';
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = Math.floor(s % 60);
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`;
}

function raceHTML(fr, etas, badge) {
  const now = fr.now, fs = fr.flights;
  const order = fs.filter(f => etas[f.id]).sort((a, b) => etas[a.id] - etas[b.id]);
  const lead = order[0], gap = order.length > 1 ? Math.round((etas[order[1].id] - etas[lead.id]) / 60) : null;
  const span = Math.max(3600, ...order.map(f => etas[f.id] - now));
  const lanes = fs.map(f => {
    const left = etas[f.id] != null ? Math.max(0, etas[f.id] - now) : null;
    const pos = left == null ? 0 : 100 - 100 * Math.min(left, span) / span;
    return `<div class="lane"><div class="top"><span><b style="color:${f.color}">${esc(f.who)}</b> · ${esc(f.label)}${lead === f ? ' 👑' : ''}</span><span class="cd">${left == null ? '—' : countdown(left)}</span></div>
      <div class="track"><div class="run" style="width:${pos}%;background:linear-gradient(90deg,transparent,${f.color})"></div><div class="jet" style="left:${pos}%">${PLANE(f.color)}</div><div class="flag">🏁</div></div></div>`;
  }).join('');
  const best = (vals, hi) => { const ok = vals.filter(v => v != null); if (ok.length < 2) return -1; const t = hi ? Math.max(...ok) : Math.min(...ok); return vals.filter(v => v === t).length > 1 ? -1 : vals.indexOf(t); };
  const row = (label, vals, show, hi) => { const w = best(vals, hi);
    return `<span class="k">${label}</span>` + vals.map((v, i) => `<b class="${i === w ? 'w' : ''}">${v == null ? '—' : show(v)}</b>`).join(''); };
  const air = f => f.pos && !f.pos.ground;
  const duel = `<div class="duel" style="grid-template-columns:auto repeat(${fs.length},1fr)">
    <span class="k">HEAD TO HEAD</span>${fs.map(f => `<b style="color:${f.color}">${esc(f.who)}</b>`).join('')}
    ${row('speed', fs.map(f => air(f) ? Math.round(f.pos.gs * MI) : null), v => v + ' mph', true)}
    ${row('altitude', fs.map(f => air(f) ? Math.round((f.pos.alt || 0) / 100) * 100 : null), v => v.toLocaleString('en-US') + ' ft', true)}
    ${row(`miles to ${fs[0].to.code}`, fs.map(f => f.pos ? Math.round(toGo(f) * MI) : null), v => v.toLocaleString('en-US'), false)}
  </div>`;
  let verdict = fs.some(f => !f.pos) ? 'Waiting for everyone to take off…' : 'Waiting for arrival estimates…';
  if (lead && gap != null) verdict = gap <= 3 ? `📸 PHOTO FINISH · <span class="big">${gap} min</span>` : `${esc(lead.who)} leads by <span class="big">${gap} min</span>`;
  const first = fs.filter(f => f.landed != null).sort((a, b) => a.landed - b.landed)[0];
  if (first) verdict = `🏆 ${esc(first.who)} wins · first into ${first.to.code}`;
  return `<h2><span>🏁 ${esc(fr.title)}</span><b>${badge}</b></h2>${lanes}${duel}<div class="verdict">${verdict}</div>`;
}

function finalHTML(fr) {
  const fs = fr.flights.map(f => ({ f, air: f.off != null ? (f.landed - f.off) / 60 : null, dist: f.trail.length && nm(f.trail[0], [f.from.lat, f.from.lon]) < 30 ? flown(f.trail) : nm([f.from.lat, f.from.lon], [f.to.lat, f.to.lon]), gs: f.max_gs, alt: f.max_alt }));
  const order = [...fs].sort((a, b) => a.f.landed - b.f.landed), win = order[0], next = order[1];
  const gap = Math.round((next.f.landed - win.f.landed) / 60);
  const best = (k, hi) => { const v = fs.map(x => x[k] || 0), t = hi ? Math.max(...v) : Math.min(...v); return v.filter(x => x === t).length > 1 ? -1 : v.indexOf(t); };
  const td = (i, v, w) => `<td class="${w === i ? 'gold' : ''}">${v}</td>`;
  const dur = m => m == null ? '—' : `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, '0')}m`;
  const row = (k, cells) => `<tr><td class="k">${k}</td>${cells.join('')}</tr>`;
  return `<div class="trophy">🏆</div>
    <h1>${esc(win.f.who)} wins the ${esc(fr.title.charAt(0).toLowerCase() + fr.title.slice(1))}!</h1>
    <div class="sub">${esc(win.f.who)} touched down ${gap} min before ${esc(next.f.who)}</div>
    <table>
      <tr><th></th>${fs.map(x => `<th style="color:${x.f.color}">${esc(x.f.who)} · ${esc(x.f.label)}</th>`).join('')}</tr>
      ${row('landed', fs.map((x, i) => td(i, fr.clock(x.f.landed), fs.indexOf(win))))}
      ${row('time in the air', fs.map((x, i) => td(i, dur(x.air), best('air', false))))}
      ${row('distance', fs.map((x, i) => td(i, mi(x.dist) + ' mi', best('dist', true))))}
      ${row('top speed', fs.map((x, i) => td(i, x.gs ? mi(x.gs) + ' mph' : '—', best('gs', true))))}
      ${row('highest', fs.map((x, i) => td(i, x.alt ? x.alt.toLocaleString('en-US') + ' ft' : '—', best('alt', true))))}
    </table>`;
}

function toastsHTML(list) {
  return list.map(text => `<div class="toast panel">${esc(text)}</div>`).join('');
}
