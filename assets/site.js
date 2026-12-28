// Renders data/indicators.json and data/heard.json. No inline scripts or style attributes (the CSP blocks them);
// sizes are set through element.style, which the CSP allows.
// Netlify's invitation and password-reset emails link to the home page with a token after "#".
// Send those straight to the sign-in page, which knows what to do with them.
if (/(?:^#|&)(?:invite|recovery|confirmation|email_change)_token=/.test(location.hash)) location.replace('/signin/' + location.hash);
(function () {
  const LEVEL = { normal: 'Normal', watch: 'Watch', act: 'Act', stale: 'No recent data' };
  const COLUMN = { global: 'The world', path: 'Ways in', nz: 'At home' };
  const BLURB = { global: 'Pressures building overseas', path: 'Whether they can reach New Zealand', nz: 'What people here would notice' };
  const REACH = { global: 'Could it reach NZ?', path: 'How it reaches NZ', nz: 'Who it affects' };
  const SHORT = { travel: 'Travel advice', outbreaks: 'Outbreaks', 'global-grids': 'Grids overseas', food: 'Food prices', geopolitics: 'Tension', 'space-weather': 'Space weather', shipping: 'Shipping',
    fuel: 'Fuel', internet: 'Internet', cyber: 'Cyber', 'nz-power': 'NZ power', 'nz-hazards': 'Hazards' };
  const SVGNS = 'http://www.w3.org/2000/svg';
  // 24×24 line icons.
  const ICON = {
    outbreaks: ['M9.5 3.5h5v6h6v5h-6v6h-5v-6h-6v-5h6z'],
    travel: ['M2.5 13.5 21 6.5c.8-.3 1.5.6 1 1.3l-2.2 2.9-14.8 6.6-3.2-2.4c-.5-.4-.4-1.2.2-1.4z', 'M7 11.5 4.5 7l2-.8 6 3.2', 'M10 15.5l1.5 4 2-.9.8-5.6'],
    'global-grids': ['M13 2 4.5 13.5H11L10 22l8.5-11.5H12L13 2z'],
    food: ['M4 10h16l-1.6 8.2a2 2 0 0 1-2 1.8H7.6a2 2 0 0 1-2-1.8L4 10z', 'M8 10l3-6M16 10l-3-6', 'M9 14v3M12 14v3M15 14v3'],
    geopolitics: ['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z', 'M3 12h18', 'M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z'],
    'space-weather': ['M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z', 'M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8'],
    shipping: ['M3 15h18l-2.5 5h-13L3 15z', 'M6 15V9h12v6', 'M12 9V4M9 4h6'],
    fuel: ['M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16', 'M3 21h14', 'M8 7h4', 'M15 10h2a2 2 0 0 1 2 2v4a1.5 1.5 0 0 0 3 0V8l-3-3'],
    internet: ['M2.5 9a14 14 0 0 1 19 0', 'M6 12.5a9 9 0 0 1 12 0', 'M9.5 16a4 4 0 0 1 5 0', 'M12 19.5h.01'],
    cyber: ['M12 3l8 3v6c0 4.8-3.4 8-8 9-4.6-1-8-4.2-8-9V6l8-3z', 'M9 12l2 2 4-4'],
    'nz-power': ['M9 2v5M15 2v5', 'M6 7h12v3a6 6 0 0 1-12 0V7z', 'M12 16v6'],
    'nz-hazards': ['M2 20 9 8l3.5 5.5L15 10l7 10H2z', 'M9 8l1.5-3M9 8 7 5.5'],
  };

  const el = (tag, attrs, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null) continue;
      if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else e.setAttribute(k, v);
    }
    kids.flat(3).forEach((k) => k != null && e.append(k));
    return e;
  };
  const svg = (tag, attrs, ...kids) => {
    const e = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    kids.flat().forEach((k) => k && e.append(k));
    return e;
  };
  const icon = (id) => svg('svg', { viewBox: '0 0 24 24', class: 'ico', 'aria-hidden': 'true' },
    (ICON[id] || ICON.geopolitics).map((d) => svg('path', { d })));
  const nzTime = (iso) => {
    if (!iso) return 'never';
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
  };
  const month = (ym) => new Date(ym + '-01T00:00:00Z').toLocaleString('en-NZ', { month: 'short', year: 'numeric', timeZone: 'UTC' });
  const asOf = (s) => {
    if (!s) return '';
    if (/^\d{4}-\d{2}$/.test(s)) return new Date(s + '-01T00:00:00Z').toLocaleString('en-NZ', { month: 'long', year: 'numeric', timeZone: 'UTC' });
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return new Date(s + 'T00:00:00Z').toLocaleString('en-NZ', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    if (/T/.test(s)) return nzTime(s);
    return s;
  };
  const safeUrl = (u) => (/^https:\/\//.test(u || '') ? u : null);
  const listJoin = (a) => (a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]);

  // ---------- small charts
  function sparkline(v) {
    const pts = v.points || [];
    if (pts.length < 2) return null;
    const W = 240, H = 52, P = 3;
    const all = v.mark != null ? pts.concat([v.mark]) : pts;
    const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
    const x = (i) => P + (i * (W - 2 * P)) / (pts.length - 1);
    const y = (val) => H - P - ((val - lo) / span) * (H - 2 * P);
    const line = pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p).toFixed(1)}`).join('');
    const area = `${line}L${x(pts.length - 1).toFixed(1)},${H}L${x(0).toFixed(1)},${H}Z`;
    const kids = [svg('path', { d: area, class: 'spark-area' }), svg('path', { d: line, class: 'spark-line' }),
      svg('circle', { cx: x(pts.length - 1), cy: y(pts[pts.length - 1]), r: 3.2, class: 'spark-dot' })];
    if (v.mark != null) kids.unshift(svg('line', { x1: 0, x2: W, y1: y(v.mark), y2: y(v.mark), class: 'spark-mark' }));
    return el('figure', { class: 'viz spark' },
      svg('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': `Trend from ${month(v.from)} to ${month(v.to)}` }, kids),
      el('figcaption', {}, el('span', { text: month(v.from) }), v.mark != null ? el('span', { class: 'mk', text: '- - ' + (v.mark_label || 'watch line') }) : null, el('span', { text: month(v.to) })));
  }

  function barChart(v) {
    const items = v.items || [];
    if (!items.length) return null;
    const box = el('div', { class: 'viz bars', role: 'img', 'aria-label': items.map((i) => `${i.label} ${i.text}`).join(', ') });
    for (const it of items) {
      const pct = Math.max(2, Math.min(100, (it.value / it.max) * 100));
      const hasMark = it.mark != null;
      const bad = hasMark && (v.bad === 'below' ? it.value < it.mark : v.bad === 'above' ? it.value >= it.mark : false);
      const fill = el('span', { class: 'fill' + (bad ? ' bad' : '') + (hasMark ? '' : ' plain') });
      fill.style.width = (it.value ? pct : 0) + '%';
      let mark = null;
      if (hasMark) { mark = el('span', { class: 'mark' }); mark.style.left = Math.min(100, (it.mark / it.max) * 100) + '%'; }
      box.append(el('div', { class: 'bar' }, el('span', { class: 'bl', text: it.label }),
        el('span', { class: 'track' }, fill, mark), el('span', { class: 'bv' + (bad ? ' bad' : ''), text: it.text })));
    }
    if (items.some((i) => i.mark != null)) box.append(el('p', { class: 'key', text: v.bad === 'below' ? '| watch if below this line' : '| watch at this line or above' }));
    return box;
  }

  const viz = (v) => (!v ? null : v.type === 'spark' ? sparkline(v) : v.type === 'bars' ? barChart(v) : null);

  // ---------- tiles
  function tile(r) {
    const lv = r.level in LEVEL ? r.level : 'stale';
    const g = r.glance || {};
    const review = r.in_review_until ? el('span', { class: 'review', text: 'New · in review' }) : null;
    const face = el('summary', { class: 'face' },
      el('div', { class: 'head' }, el('span', { class: 'badge ' + lv }, icon(r.id)), el('h3', {}, r.area, review), el('span', { class: 'pill ' + lv, text: LEVEL[lv] })));
    if (lv === 'stale') {
      face.append(el('p', { class: 'big' }, el('span', { class: 'num', text: '–' }), el('span', { class: 'lbl', text: 'No recent reading from the source' })));
    } else {
      face.append(el('p', { class: 'big' }, el('span', { class: 'num', text: g.big || '' }), el('span', { class: 'lbl', text: g.label || '' })));
      if (lv === 'act' && r.act) face.append(el('blockquote', { class: 'quote', text: '“' + r.act.quote + '” — ' + r.act.by }));
      const v = viz(g.viz);
      if (v) face.append(v);
    }
    face.append(el('span', { class: 'more', text: 'More' }));
    const src = safeUrl(r.source_url);
    const body = el('div', { class: 'body' },
      el('p', { class: 'what', text: lv === 'stale' ? `Not read successfully since ${nzTime(r.last_ok)}, so this light can't be trusted right now.` : r.what }),
      lv === 'act' && r.act && safeUrl(r.act.url) ? el('p', {}, el('a', { href: r.act.url, text: 'Read the official instruction' })) : null,
      g.list && g.list.length && lv !== 'stale' ? el('div', { class: 'q' }, el('b', { text: g.list_title || 'Details' }),
        el('ul', { class: 'srclist' }, g.list.map((it) => el('li', {},
          safeUrl(it.url) ? el('a', { href: it.url, text: it.title }) : el('span', { text: it.title }),
          it.text ? el('span', { class: 'said-by', text: '\u201C' + it.text + '\u201D' }) : null)))) : null,
      r.in_review_until ? el('p', { class: 'meta', text: `New signal, in review until ${asOf(r.in_review_until)}: its threshold is being checked against real readings, so it isn't counted in the headline yet.` }) : null,
      el('p', { class: 'q' }, el('b', { text: REACH[r.layer] || 'Reach' }), r.reach),
      r.not_meaning ? el('p', { class: 'q' }, el('b', { text: 'What it doesn\u2019t mean' }), r.not_meaning) : null,
      el('p', { class: 'q' }, el('b', { text: 'When it changes level' }), r.threshold),
      el('p', { class: 'meta' }, 'Source: ', src ? el('a', { href: src, text: r.source_name }) : r.source_name,
        r.as_of ? ' · data as of ' + asOf(r.as_of) : '', ' · checked ' + nzTime(r.last_ok)));
    return el('details', { class: 'tile ' + lv, id: 'sig-' + r.id }, face, body);
  }

  function render(d) {
    const all = d.indicators || [];
    const rows = all.filter((r) => !r.in_review_until);
    const reviewing = all.filter((r) => r.in_review_until);
    const flagged = rows.filter((r) => r.level === 'watch' || r.level === 'act');
    const acts = rows.filter((r) => r.level === 'act');
    const stale = rows.filter((r) => r.level === 'stale');
    const h = document.getElementById('headline');
    h.textContent = '';
    if (flagged.length) h.append(el('span', { class: 'hn watch', text: String(flagged.length) }), ` of ${rows.length} signals to watch`);
    else h.append(`All ${rows.length - stale.length} signals we can read are normal`);
    const bits = [];
    if (flagged.length) bits.push(listJoin(flagged.map((r) => SHORT[r.id] || r.area)) + (flagged.length > 1 ? ' are' : ' is') + ' outside the usual range.');
    bits.push(acts.length ? `An official body has asked people to act on ${listJoin(acts.map((r) => (SHORT[r.id] || r.area).toLowerCase()))}.` : 'No official body is asking you to do anything.');
    if (stale.length) bits.push(`${listJoin(stale.map((r) => SHORT[r.id] || r.area))}: no recent data.`);
    if (reviewing.length) bits.push(`New and in review: ${listJoin(reviewing.map((r) => (SHORT[r.id] || r.area).toLowerCase()))}.`);
    document.getElementById('subline').textContent = bits.join(' ');
    document.getElementById('upd').textContent = nzTime(d.generated_at);

    const strip = document.getElementById('strip');
    const board = document.getElementById('board');
    strip.textContent = ''; board.textContent = '';
    (d.layers || []).forEach((L, i) => {
      const mine = all.filter((r) => r.layer === L.id);
      if (i) strip.append(el('span', { class: 'arrow', 'aria-hidden': 'true', text: '→' }));
      strip.append(el('div', { class: 'grp' }, el('span', { class: 'gl', text: COLUMN[L.id] || L.name }),
        el('div', { class: 'dots' }, mine.map((r) => el('a', { class: 'dot ' + r.level, href: '#sig-' + r.id, title: `${r.area}: ${LEVEL[r.level] || r.level}` },
          icon(r.id), el('span', { text: SHORT[r.id] || r.area }))))));
      board.append(el('section', { class: 'col' }, el('h2', {}, el('span', { class: 'step', text: String(i + 1) }), COLUMN[L.id] || L.name),
        el('p', { class: 'sub', text: BLURB[L.id] || L.blurb }), mine.map(tile)));
    });
    // A link to a tile (from the strip, or #sig-… in the address) opens it.
    const target = location.hash && document.getElementById(location.hash.slice(1));
    if (target && target.tagName === 'DETAILS') { target.open = true; target.scrollIntoView(); }
    // A link from the strip opens the tile it points to.
    strip.addEventListener('click', (e) => {
      const a = e.target.closest('a.dot');
      if (a) { const t = document.querySelector(a.getAttribute('href')); if (t) t.open = true; }
    });
  }

  function renderHeard(h) {
    const box = document.getElementById('heard-cards');
    const today = new Date().toISOString().slice(0, 10);
    const cards = (h.cards || []).filter((c) => !c.expires || c.expires >= today);
    if (!cards.length) { box.append(el('p', { class: 'empty', text: 'Nothing to check right now.' })); return; }
    for (const c of cards) {
      const risk = (c.risk_nz || '').split('.')[0];
      box.append(el('details', { class: 'hcard' },
        el('summary', {},
          el('div', { class: 'claim' }, el('span', { class: 'tag', text: 'Going round' }), el('p', { class: 'said', text: c.heard }), c.seen_in ? el('p', { class: 'meta', text: c.seen_in }) : null),
          el('div', { class: 'check' }, el('span', { class: 'tag ok', text: 'Checked' }), el('p', { class: 'riskline' }, 'Risk to NZ: ', el('b', { text: risk })),
            el('span', { class: 'more', text: 'What the source says' }))),
        el('div', { class: 'body' },
          el('p', { text: c.source_says }),
          el('p', { class: 'q' }, el('b', { text: 'Risk to New Zealand' }), c.risk_nz),
          el('p', { class: 'q' }, el('b', { text: 'What would change that' }), c.would_change),
          el('p', { class: 'meta' }, 'Sources: ', (c.sources || []).map((s, i) => [i ? ', ' : '', safeUrl(s.url) ? el('a', { href: s.url, text: s.name }) : s.name]), ' · added ' + asOf(c.added)))));
    }
  }

  fetch('/data/indicators.json', { cache: 'no-cache' }).then((r) => r.json()).then(render).catch(() => {
    document.getElementById('headline').textContent = 'The latest signals couldn\u2019t be loaded. Please try again shortly.';
  });
  fetch('/data/heard.json', { cache: 'no-cache' }).then((r) => r.json()).then(renderHeard).catch(() => {});
})();
