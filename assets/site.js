// Renders data/indicators.json and data/heard.json. No inline scripts (the CSP blocks them).
(function () {
  const LEVEL = { normal: 'Normal', watch: 'Watch', act: 'Act', stale: 'Stale' };
  const REACH = { global: 'How it could reach NZ', path: 'How it reaches NZ', nz: 'Who it affects' };
  const el = (tag, attrs, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else e.setAttribute(k, v);
    }
    kids.flat(3).forEach((k) => k != null && e.append(k));
    return e;
  };
  const nzTime = (iso) => {
    if (!iso) return 'never';
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
  };
  const asOf = (s) => {
    if (!s) return '';
    if (/^\d{4}-\d{2}$/.test(s)) return new Date(s + '-01T00:00:00Z').toLocaleString('en-NZ', { month: 'long', year: 'numeric', timeZone: 'UTC' });
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return new Date(s + 'T00:00:00Z').toLocaleString('en-NZ', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    if (/T/.test(s)) return nzTime(s);
    return s;
  };
  const safeUrl = (u) => (/^https:\/\//.test(u || '') ? u : null);

  function card(r) {
    const lv = r.level in LEVEL ? r.level : 'stale';
    const c = el('article', { class: 'card ' + lv },
      el('div', { class: 'top' }, el('h3', { text: r.area }), el('span', { class: 'pill ' + lv, text: LEVEL[lv] })));
    if (lv === 'act' && r.act) {
      const link = safeUrl(r.act.url);
      c.append(el('p', { class: 'q' }, el('b', { text: 'Official instruction' })),
        el('blockquote', { class: 'quote', text: r.act.quote }),
        el('p', { class: 'meta' }, '— ' + r.act.by + ' ', link ? el('a', { href: link, text: 'source' }) : null));
    }
    if (lv === 'stale') c.append(el('p', { class: 'what', text: 'This source hasn\u2019t been read successfully since ' + nzTime(r.last_ok) + ', so this light can\u2019t be trusted right now. Last reading: ' + (r.what || '') }));
    else c.append(el('p', { class: 'what', text: r.what }));
    c.append(el('p', { class: 'q' }, el('b', { text: REACH[r.layer] || 'Reach' }), r.reach));
    if (r.not_meaning) c.append(el('p', { class: 'q' }, el('b', { text: 'What it doesn\u2019t mean' }), r.not_meaning));
    const src = safeUrl(r.source_url);
    c.append(el('p', { class: 'meta' }, 'Source: ', src ? el('a', { href: src, text: r.source_name }) : r.source_name,
      r.as_of ? ' · data as of ' + asOf(r.as_of) : '', ' · checked ' + nzTime(r.last_ok)));
    c.append(el('details', {}, el('summary', { text: 'When this changes level' }), el('p', { text: r.threshold })));
    return c;
  }

  function render(d) {
    const rows = d.indicators || [];
    const at = rows.filter((r) => r.level === 'watch' || r.level === 'act');
    const acts = rows.filter((r) => r.level === 'act');
    const paths = rows.filter((r) => r.layer === 'path' && (r.level === 'watch' || r.level === 'act'));
    const stale = rows.filter((r) => r.level === 'stale');
    document.getElementById('headline').textContent = at.length
      ? `${at.length} of ${rows.length} areas at watch${acts.length ? `, ${acts.length} with an official instruction` : ''}.`
      : `All ${rows.length - stale.length} areas we can read are normal.`;
    document.getElementById('subline').textContent = (paths.length
      ? 'Paths into New Zealand affected: ' + paths.map((r) => r.area.toLowerCase()).join(', ') + '.'
      : 'No paths into New Zealand affected.') + (stale.length ? ` ${stale.length} source${stale.length > 1 ? 's' : ''} couldn\u2019t be read recently and ${stale.length > 1 ? 'are' : 'is'} shown as stale.` : '');
    document.getElementById('upd').textContent = nzTime(d.generated_at);
    const box = document.getElementById('layers');
    box.textContent = '';
    for (const L of d.layers || []) {
      const mine = rows.filter((r) => r.layer === L.id);
      box.append(el('section', { class: 'layer', id: 'layer-' + L.id },
        el('h2', { text: L.name }), el('p', { class: 'sub', text: L.blurb }),
        el('div', { class: 'grid' }, mine.map(card))));
    }
  }

  function renderHeard(h) {
    const box = document.getElementById('heard-cards');
    const today = new Date().toISOString().slice(0, 10);
    const cards = (h.cards || []).filter((c) => !c.expires || c.expires >= today);
    if (!cards.length) { box.append(el('p', { class: 'empty', text: 'Nothing to check right now.' })); return; }
    for (const c of cards) {
      box.append(el('article', { class: 'card' },
        el('h3', { text: 'Heard: ' + c.heard }),
        c.seen_in ? el('p', { class: 'meta', text: 'Seen in ' + c.seen_in }) : null,
        el('p', { class: 'q' }, el('b', { text: 'What the source says' }), c.source_says),
        el('p', { class: 'q' }, el('b', { text: 'Risk to New Zealand' }), c.risk_nz),
        el('p', { class: 'q' }, el('b', { text: 'What would change that' }), c.would_change),
        el('p', { class: 'meta' }, 'Sources: ', (c.sources || []).map((s, i) => [i ? ', ' : '', safeUrl(s.url) ? el('a', { href: s.url, text: s.name }) : s.name]), ' · added ' + asOf(c.added))));
    }
  }

  fetch('/data/indicators.json', { cache: 'no-cache' }).then((r) => r.json()).then(render).catch(() => {
    document.getElementById('headline').textContent = 'The latest signals couldn\u2019t be loaded. Please try again shortly.';
  });
  fetch('/data/heard.json', { cache: 'no-cache' }).then((r) => r.json()).then(renderHeard).catch(() => {});
})();
