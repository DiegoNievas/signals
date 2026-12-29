// Signals Desk: restricted working view. Builds every element with textContent; nothing is parsed as HTML.
(() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const link = (href, text) => { const a = el('a', null, text); if (/^https?:\/\//.test(href || '')) { a.href = href; a.rel = 'noopener'; } return a; };
  const nz = (iso) => iso ? new Date(iso).toLocaleString('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '—';
  // A bare date (2026-12-23) is already a New Zealand date: show it as is, without a time-zone shift.
  const day = (d) => !d ? '' : d.length === 10 ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-NZ', { timeZone: 'UTC', day: 'numeric', month: 'short' })
    : new Date(d).toLocaleDateString('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'short' });
  const LV = { normal: 'Normal', watch: 'Watch', act: 'Act', stale: 'No recent data' };
  const get = (u) => fetch(u, { credentials: 'same-origin', cache: 'no-store' }).then((r) => {
    if (r.status === 401 || r.redirected && /signin/.test(r.url)) { location.href = '/signin/?locked=1'; throw new Error('locked'); }
    if (!r.ok) throw new Error(u + ' ' + r.status); return r.json();
  });
  const empty = (box, text) => { box.replaceChildren(el('p', 'dnote', text)); };

  function early(desk) {
    const items = [];
    for (const s of desk.signals) for (const g of s.gauges) if (g.closeness != null) items.push({ s, g });
    items.sort((a, b) => b.g.closeness - a.g.closeness);
    const box = $('early-list'); box.replaceChildren();
    for (const { s, g } of items) {
      const past = g.closeness >= 1, near = !past && g.closeness >= 0.8;
      const c = el('div', 'gcard' + (past ? ' past' : near ? ' near' : ''));
      const top = el('div', 'ghead'); top.append(el('b', null, s.area), el('span', 'pill ' + (past ? 'watch' : near ? 'near' : 'normal'), past ? 'Past the line' : near ? 'Near the line' : 'Clear'));
      c.append(top, el('div', 'glabel', g.label));
      // Bar: scale so the line sits at 70% of the track.
      const unit = g.unit || '', scale = (Math.max(g.line, 1e-9)) / 0.7;
      const pos = (v) => Math.max(0, Math.min(100, (v / scale) * 100));
      const tr = el('div', 'gtrack'), fill = el('div', 'gfill'), mark = el('div', 'gmark');
      fill.style.width = pos(Math.max(0, g.value)) + '%'; mark.style.left = '70%'; tr.append(fill, mark);
      if (g.week_ago != null) { const w = el('div', 'gweek'); w.style.left = pos(Math.max(0, g.week_ago)) + '%'; w.title = 'About a week ago'; tr.append(w); }
      c.append(tr);
      const fmt = (v) => (typeof v === 'number' ? (Math.round(v * 10) / 10).toLocaleString('en-NZ') : v) + unit;
      const status = past ? 'past the line' : near ? 'near the line' : 'clear of the line';
      const line = el('div', 'gnums'); line.append(el('span', 'gv', fmt(g.value)), el('span', null, ` · line ${g.bad === 'below' ? 'below ' : ''}${fmt(g.line)} · ${status}`));
      c.append(line);
      if (g.week_ago != null) {
        const d = g.value - g.week_ago, worse = g.bad === 'below' ? d < 0 : d > 0;
        c.append(el('div', 'gtrend' + (d === 0 ? '' : worse ? ' worse' : ' better'), d === 0 ? `Same as ${day(g.week_ago_date)}` : `${worse ? 'Moving towards' : 'Moving away from'} the line: ${fmt(g.week_ago)} on ${day(g.week_ago_date)}`));
      } else c.append(el('div', 'gtrend', 'Trend appears after a week of readings'));
      if (s.since) {
        // A signal can have several figures: say which one put it at its level, so a clear figure
        // on a signal at Watch doesn't read as a contradiction.
        const lv = LV[s.level] || s.level, others = s.gauges.filter((x) => x !== g && x.closeness != null && x.closeness >= 1);
        const t = (s.level === 'watch' || s.level === 'act') && !past && others.length
          ? `${s.area} is at ${lv} since ${day(s.since)} because of ${others.length > 1 ? 'other figures' : 'another figure'}: ${others.map((x) => x.label).join(', ')}`
          : `${s.area}: ${lv} since ${day(s.since)}`;
        c.append(el('div', 'gsince', t));
      }
      box.append(c);
    }
    const stale = desk.signals.filter((s) => s.level === 'stale').map((s) => s.area);
    if (stale.length) box.append(el('p', 'dnote wide', 'No recent data, so no figures: ' + stale.join(', ') + '.'));
  }

  function assessment(a) {
    const box = $('assess-body');
    if (!a) return empty(box, 'No assessment written yet.');
    box.replaceChildren();
    box.append(el('p', 'dmeta', `Written ${day(a.written)}${a.by ? ' by ' + a.by : ''}. Built on the signals as they stood then; check the public page for the current figures.`));
    if (a.summary) box.append(el('p', 'dlead', a.summary));
    for (const it of a.items || []) {
      const d = el('div', 'aitem');
      const h = el('h3', null, it.title); if (it.confidence) h.append(el('span', 'conf ' + it.confidence, 'Confidence: ' + it.confidence));
      d.append(h);
      for (const para of String(it.body || '').split(/\n\n+/)) d.append(el('p', null, para));
      if (it.watch_for) d.append(el('p', 'wf', 'What would change this: ' + it.watch_for));
      if ((it.sources || []).length) { const p = el('p', 'srcs', 'Facts drawn on: '); it.sources.forEach((s, i) => { if (i) p.append(', '); p.append(link(s.url, s.name)); }); d.append(p); }
      box.append(d);
    }
  }

  function news(n) {
    const areas = $('news-areas'), list = $('news-list');
    if (!n || !(n.stories || []).length) { empty(areas, 'No conflict headlines collected yet.'); list.replaceChildren(); return; }
    areas.replaceChildren(el('h3', null, 'Where the reporting is'), el('p', 'dmeta', 'Stories per area in the last 24 hours (bar) and 7 days. More coverage means more reporting, not necessarily more fighting.'));
    const max = Math.max(1, ...n.theatres.map((t) => t.day));
    for (const t of n.theatres) {
      const r = el('div', 'nrow'), tr = el('div', 'gtrack'), f = el('div', 'gfill');
      f.style.width = (100 * t.day / max) + '%'; tr.append(f);
      const a = el('a', 'nname', t.theatre); a.href = '#news-' + t.theatre.replace(/\W+/g, '-').toLowerCase();
      r.append(a, tr, el('span', 'ncount', `${t.day} · ${t.week}`)); areas.append(r);
    }
    const errs = Object.keys(n.errors || {});
    areas.append(el('p', 'dmeta', `Collected ${nz(n.generated_at)}${errs.length ? ' · not read this time: ' + errs.join(', ') : ''}`));
    list.replaceChildren();
    for (const t of n.theatres) {
      const box = el('details', 'dcard nbox'); box.id = 'news-' + t.theatre.replace(/\W+/g, '-').toLowerCase();
      if (t.day > 0) box.open = true;
      const sm = el('summary'); sm.append(el('b', null, t.theatre), el('span', 'dmeta', ` ${t.day} in 24 hours · ${t.week} in 7 days`)); box.append(sm);
      const stories = n.stories.filter((s) => s.theatre === t.theatre);
      const outlets = stories.filter((s) => s.kind === 'outlet'), wide = stories.filter((s) => s.kind !== 'outlet');
      const item = (s) => {
        const p = el('p', 'nitem'); p.append(link(s.url, s.title));
        const others = (s.also || []).filter((a) => a.kind === 'outlet').map((a) => a.source), more = (s.also || []).length - others.length;
        p.append(el('span', 'dmeta', ` · ${s.source}, ${nz(s.published)}${others.length ? ' · also ' + [...new Set(others)].join(', ') : ''}${more ? ` · ${more} more outlet${more > 1 ? 's' : ''}` : ''}`));
        return p;
      };
      outlets.slice(0, 12).forEach((s) => box.append(item(s)));
      if (wide.length) {
        const w = el('details', 'nwide'); w.append(el('summary', null, `Wider net (GDELT, outlets not vetted): ${wide.length}`));
        wide.slice(0, 15).forEach((s) => w.append(item(s))); box.append(w);
      }
      list.append(box);
    }
  }

  function leads(l) {
    const box = $('leads-body');
    if (!l || !(l.items || []).length) return empty(box, 'Nothing being checked right now.');
    box.replaceChildren();
    if (l.updated) box.append(el('p', 'dmeta', 'Updated ' + day(l.updated)));
    for (const it of l.items) {
      const c = el('div', 'dcard leadcard');
      const h = el('div', 'ghead'); h.append(el('b', null, it.claim), el('span', 'pill ' + ({ confirmed: 'normal', 'not borne out': 'stale' }[it.status] || 'watch'), it.status || 'checking'));
      c.append(h);
      if (it.seen) c.append(el('p', 'dmeta', 'Seen: ' + it.seen));
      if (it.so_far) c.append(el('p', null, 'So far: ' + it.so_far));
      if (it.would_confirm) c.append(el('p', 'wf', 'Would confirm it: ' + it.would_confirm));
      if ((it.links || []).length) { const p = el('p', 'srcs', 'Links: '); it.links.forEach((s, i) => { if (i) p.append(', '); p.append(link(s.url, s.name)); }); c.append(p); }
      box.append(c);
    }
  }

  function trials(t) {
    const box = $('trials-list'); box.replaceChildren();
    for (const x of t.trials || []) {
      const c = el('div', 'gcard' + (x.level === 'watch' ? ' near' : ''));
      const h = el('div', 'ghead'); h.append(el('b', null, x.name), el('span', 'pill ' + (x.error && !x.level ? 'stale' : x.level || 'stale'), x.level ? (x.level === 'watch' ? 'Would be watch' : 'Would be normal') : 'Not read'));
      c.append(h);
      if (x.glance && x.glance.big != null) { const b = el('div', 'gnums'); b.append(el('span', 'gv', x.glance.big), el('span', null, ' ' + x.glance.label)); c.append(b); }
      if (x.what) c.append(el('p', null, x.what));
      for (const r of (x.glance && x.glance.list) || []) { const p = el('p', 'q'); p.append(link(r.url, r.title)); if (r.text) p.append(el('span', 'qt', ' “' + (r.text.length > 200 ? r.text.slice(0, 200).replace(/\s+\S*$/, '') + '…' : r.text) + '”')); c.append(p); }
      c.append(el('p', 'dmeta', 'Rule: ' + x.rule), el('p', 'dmeta', 'Why it is on trial: ' + x.why));
      const s = el('p', 'dmeta', 'Source: '); s.append(link(x.source_url, x.source_name)); if (x.last_ok) s.append(` · last read ${nz(x.last_ok)}`); c.append(s);
      if (x.error) c.append(el('p', 'bad', 'Last attempt failed: ' + x.error));
      box.append(c);
    }
  }

  function health(ind, hist) {
    const sb = $('health-sources'); sb.replaceChildren();
    const t = el('table', 'htab'); const hr = el('tr'); ['Signal', 'Level', 'Last good read', 'Problem'].forEach((h) => hr.append(el('th', null, h))); t.append(hr);
    for (const r of ind.indicators) {
      const tr = el('tr'); const a = el('td'); a.append(link(r.source_url, r.area));
      tr.append(a, el('td', null, LV[r.level] || r.level), el('td', null, nz(r.last_ok)), el('td', r.error ? 'bad' : null, r.error || '—')); t.append(tr);
    }
    sb.append(t);
    const cb = $('health-changes'); cb.replaceChildren();
    const ch = (hist.changes || []).slice(-15).reverse();
    if (!ch.length) cb.append(el('p', 'dnote', 'No level changes recorded yet. Recording started on 23 December 2026.'));
    for (const c of ch) cb.append(el('p', 'hrow', `${nz(c.at)} · ${c.area}: ${LV[c.from] || c.from} → ${LV[c.to] || c.to}`));
    const rb = $('health-runs'); rb.replaceChildren();
    for (const r of (hist.runs || []).slice(-8).reverse()) {
      const errs = Object.keys(r.errors || {});
      rb.append(el('p', 'hrow' + (errs.length ? ' warnrow' : ''), `${nz(r.at)} · ${errs.length ? 'failed: ' + errs.join(', ') : 'all sources read'}`));
    }
  }

  // Summary strip: four plain counts, each worked out from the data shown further down.
  const kpi = (label, n, of, detail, tone) => {
    const k = el('div', 'kpi' + (tone ? ' ' + tone : '')); const num = el('div', 'kn', String(n));
    if (of != null) num.append(el('small', null, ' / ' + of));
    k.append(el('div', 'kl', label), num, el('div', 'kd', detail)); return k;
  };
  const kpis = { };
  const drawKpis = () => $('kpis').replaceChildren(...['watch', 'near', 'news', 'src'].filter((k) => kpis[k]).map((k) => kpis[k]));

  get('/desk/data/news.json').then((n) => {
    const day = (n.theatres || []).reduce((a, t) => a + t.day, 0), top = (n.theatres || [])[0];
    kpis.news = kpi('Conflict stories · 24 h', day, null, top ? 'Most: ' + top.theatre : 'None collected', null); drawKpis();
    return n;
  }).then(news).catch((e) => { if (e.message !== 'locked') empty($('news-areas'), 'Conflict news could not be loaded.'); });
  Promise.all([get('/desk/data/desk.json'), get('/desk/data/trials.json'), get('/desk/data/history.json'), get('/data/indicators.json')])
    .then(([desk, tr, hist, ind]) => {
      $('upd').textContent = nz(desk.generated_at); early(desk); trials(tr); health(ind, hist);
      const rows = ind.indicators, w = rows.filter((r) => r.level === 'watch' || r.level === 'act');
      kpis.watch = kpi('Signals at watch', w.length, rows.length, w.length ? w.map((r) => r.area).join(', ') : 'All within the usual range', w.length ? 'warn' : 'ok');
      const g = []; for (const s of desk.signals) for (const x of s.gauges) if (x.closeness != null) g.push(x);
      const near = g.filter((x) => x.closeness >= 0.8), past = near.filter((x) => x.closeness >= 1).length;
      kpis.near = kpi('Figures near or past their line', near.length, g.length, `${past} past · ${near.length - past} near`, near.length ? 'warn' : 'ok');
      const bad = rows.filter((r) => r.error || r.level === 'stale');
      kpis.src = kpi('Sources not read', bad.length, rows.length, bad.length ? bad.map((r) => r.area).join(', ') : 'Every source read last run', bad.length ? 'warn' : 'ok');
      drawKpis();
    })
    .catch((e) => { if (e.message !== 'locked') empty($('early-list'), 'The Desk data could not be loaded. Try again shortly.'); });
  get('/api/desk-notes').then((n) => { assessment(n.assessment); leads(n.leads); })
    .catch((e) => { if (e.message !== 'locked') { empty($('assess-body'), 'The private notes could not be loaded.'); empty($('leads-body'), ''); } });
})();
