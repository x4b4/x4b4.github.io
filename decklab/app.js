(() => {
  'use strict';
  const L = window.DeckLab, view = document.getElementById('view'), peek = document.getElementById('peek');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const count = (n, w) => `${n.toLocaleString('en-US')} ${w}${n === 1 ? '' : 's'}`;
  const money = n => '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const saleMoney = n => Number.isFinite(n) && n > 0 ? money(n) : 'Unavailable';
  const priceLabel = (label, value) => `<span class="price-label">${esc(label)}</span>${esc(value)}`;
  const date = d => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const FORMATS = ['TCG', 'OCG', 'Genesys'], IMG = 'https://images.ygoprodeck.com/images/';
  const S = { cards: [], byId: new Map(), aliases: {}, decks: [], events: [], latest: '',
    ui: { cards: { fmt: 'TCG', q: '', searchIn: 'Name', attribute: '', race: '', scale: '', monsterFiltersOpen: false, pointsCap: '', limit: '' }, banlist: { fmt: 'TCG', q: '', page: 0 }, types: { fmt: 'TCG', q: '', page: 0, sort: '', period: '30' }, events: { fmt: 'TCG', q: '', page: 0 }, check: { fmt: 'TCG', q: '', editing: false, name: '' }, owned: { fmt: 'TCG', page: 0, sort: '', budget: '' }, band: 0, marketQuery: '' } };
  const version = new URL(document.currentScript.src).search; // set by source/stamp.py
  const json = async url => { const r = await fetch(url + version); if (!r.ok) throw Error(`${r.status} from ${url}`); return r.json(); };
  let textJob; const texts = () => textJob ||= json('data/text.json').then(base => { if (!base || typeof base !== 'object' || Array.isArray(base)) throw Error('Invalid card text'); return {...base, ...(S.catalogDelta?.texts || {})}; }).catch(e => { textJob = null; throw e; });
  let effectIndex, effectJob;
  const effects = () => effectJob ||= texts().then(text => effectIndex = L.cardTextIndex(text)).catch(e => { effectJob = null; throw e; });
  let homeJob; const home = () => homeJob ||= json('data/home.json').then(h => S.home = h).catch(e => { homeJob = null; throw e; });
  // Market prices are a daily server-generated TCGCSV snapshot, never fetched from TCGCSV by the browser.
  let pricesJob;
  const currentPrices = () => pricesJob ||= json('data/market_prices.json').then(p => {
    if (p.version !== 1 || !Array.isArray(p.rows) || !Number.isFinite(Date.parse(p.updated_at))) return null;
    return S.marketPrices = p;
  }).catch(() => null);
  const priceNorm = value => String(value ?? '').normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase();
  const marketRows = (full, setName) => (S.marketPrices?.rows || []).filter(r =>
    priceNorm(r.product_name) === priceNorm(full) && priceNorm(r.set_name) === priceNorm(setName));
  function priceSnapshot() {
    const p = S.marketPrices;
    if (!p) return { label: 'Market price', note: 'Market price snapshot unavailable', stale: true };
    const ts = Date.parse(p.updated_at), ms = Date.now() - ts;
    const stale = ms > 48 * 3600 * 1000 || ms < -300000;
    const day = new Date(ts).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' });
    return { label: stale ? 'Cached price (stale)' : 'Market price', note: `${day} UTC · ${stale ? 'Stale snapshot' : 'Daily snapshot (not live)'}`, stale };
  }
  const marketMoney = value => Number.isFinite(value) && value >= 0 ? money(value) : 'Unavailable';
  function marketValues(rows) {
    const { label } = priceSnapshot();
    if (!rows.length) return priceLabel(label, 'Unavailable');
    return rows.map(r => `<span class="market-value">${priceLabel(label + (rows.length > 1 && r.edition ? ' · ' + r.edition : ''), marketMoney(r.market_price))}</span>`).join('');
  }
  const pricesAbout = () => '<details class="data-details"><summary>About prices</summary><p class="caption">TCGplayer via TCGCSV. Daily snapshot of exact matched products in ranked sets only, not every printing. Missing quotes stay unavailable. Check the individual TCGplayer product for a live price.</p></details>';
  function productLink(row) {
    if (!Number.isSafeInteger(row.product_id) || row.product_id <= 0) return '';
    return `<a class="sale-live" href="https://www.tcgplayer.com/product/${row.product_id}" target="_blank" rel="noopener" aria-label="Check TCGplayer: ${esc(row.product_name)} ${esc(row.number)} ${esc(row.rarity)}">TCGplayer ↗</a>`;
  }
  const $ = s => view.querySelector(s), set = html => { view.innerHTML = html; };
  const nameOf = id => S.byId.get(id)?.name ?? `Card #${id}`;
  const art = id => id ? ` style="--art:url('${IMG}cards_cropped/${+id}.jpg')"` : '';
  const ev = d => S.events[d.event];
  const rank = L.placing;

  /* ---- paper deck list: on a page with a deck, printing gives the list instead of the screen ---- */
  let paper = null; // { deck, title, details, own } for the deck on this page
  const sheet = document.getElementById('paper');
  addEventListener('beforeprint', () => {
    document.body.classList.toggle('has-paper', !!paper);
    if (!paper) return;
    sheet.innerHTML = `<h1>${esc(paper.title)}</h1>${paper.own ? '<p class="blanks"><span>Name</span><span>Event</span><span>Date</span></p>' : `<p>${esc(paper.details)}</p>`}<div>${L.paperList(paper.deck, S.byId).map(([label, total, rows]) => `<section><h2>${label}<b>${total}</b></h2><ul>${rows.map(([name, n]) => `<li><b>${n}</b>${esc(name)}</li>`).join('')}</ul></section>`).join('')}</div>`;
  });

  /* ---- cards ---- */
  const forbiddenSymbol = '<svg class="ban-symbol" width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="8" cy="8" r="6"/><path d="M3.75 12.25 12.25 3.75" stroke-linecap="round"/></svg>';
  const statusBadge = (kind, label, value) => `<span class="ban-badge ${kind}" role="img" aria-label="${esc(label)}" title="${esc(label)}">${value === '⊘' ? forbiddenSymbol : esc(value)}</span>`;
  const statusValue = (c, fmt) => c ? S.formatLimits?.[fmt]?.get(c.id) ?? (fmt === 'Genesys' ? c.points : fmt === 'OCG' ? c.ocg : c.tcg) : null;
  function badge(c, fmt, all) {
    if (!c) return '';
    if (fmt === 'Genesys') {
      if (/Link|Pendulum|Token/.test(c.type)) return statusBadge('genesys-b0', 'Not allowed in Genesys', '⊘');
      const points = statusValue(c, fmt);
      return points != null && (points > 0 || all) ? statusBadge('pts', `${points} Genesys points per copy`, points) : '';
    }
    const n = statusValue(c, fmt); if (n == null || (n === 3 && !all)) return '';
    return statusBadge('b' + n, `${['Banned', 'Limited', 'Semi-Limited', 'Unlimited'][n]} in ${fmt}`, n || '⊘');
  }
  const item = (id, fmt, mark, label = '', image = id) => `<a class="ygo-item" href="#card/${id}" data-card="${id}" data-img="${image}"><span class="ygo-art"><img src="${IMG}cards_small/${image}.jpg" alt="" width="168" height="246" loading="lazy" decoding="async">${badge(S.byId.get(id), fmt)}${mark}</span><span class="ygo-name">${esc(nameOf(id))}${label}</span></a>`;
  const shareLabel = share => share == null ? '' : `<span class="usage-label">${share < 1 ? Math.min(99, Math.round(share * 100)) : 100}%</span>`;
  const deckGrid = (m, fmt, images, shares) => `<div class="ygo-grid">${[...m].map(([id, n]) => item(id, fmt, `<span class="ygo-qty">${n}x</span>`, shareLabel(shares?.get(id)), images?.get(id))).join('')}</div>`;

  const moveTarget = (section, id) => section === 'side' ? L.isExtra(S.byId.get(id).type) ? 'extra' : 'main' : 'side';
  const sectionName = section => section[0].toUpperCase() + section.slice(1);
  const editGrid = (m, fmt, images, section, total) => `<div class="ygo-grid">${[...m].map(([id, n]) => {
    const target = sectionName(moveTarget(section, id));
    return `<div>${item(id, fmt, '', '', images.get(id))}<div class="copies"><button data-edit="${section}-${id}-less" aria-label="Remove one ${esc(nameOf(id))}">−</button><b>${n}</b><button data-edit="${section}-${id}-more" aria-label="Add one ${esc(nameOf(id))}"${total(id) >= 3 ? ' disabled' : ''}>+</button></div><button class="move-copy" data-move="${section}-${id}" aria-label="Move one ${esc(nameOf(id))} from ${sectionName(section)} to ${target} Deck">→ ${target}</button></div>`;
  }).join('')}</div>`;

  /** What a list and its closest tournament decks don't share. */
  function diffPanel(deck, near, fmt) {
    const panel = document.createElement('details'), others = near.filter(n => n.share < 1);
    if (!others.length) { panel.hidden = true; return panel; }
    panel.className = 'data-details deck-diff';
    panel.innerHTML = `<summary>See what's different</summary><label class="field">Compare with<select>${others.map(({ deck: d, share }, i) => `<option value="${i}">${Math.round(share * 100)}% · ${esc(ev(d).name)}</option>`).join('')}</select></label><div></div>`;
    const select = panel.querySelector('select');
    const side = (title, m, images) => {
      let cost = 0, partial = false; for (const [id, n] of m) { const p = S.byId.get(id)?.price; if (p != null) cost += p * n; else partial = true; }
      return m.size ? `<h3 class="section-heading">${title} · ${count(L.size(m), 'card')}${cost ? ` <small>About ${money(cost)}${partial ? ' (partial)' : ''}</small>` : ''}</h3>${deckGrid(m, fmt, images)}` : '';
    };
    const show = () => { hidePeek(); const other = others[+select.value].deck, { mine, theirs } = L.deckDiff(deck, other); panel.lastElementChild.innerHTML = side('More in this deck', mine, deck.images) + side('More in the tournament deck', theirs, other.images) + '<p class="caption">Main and Extra Deck only.</p>'; };
    select.onchange = show; show();
    return panel;
  }

  /** Draw five random Main Deck cards, then one at a time. Picked starters show the odds of opening any of them. */
  const myStarters = new Set(); // your own deck's picks, kept while you edit it
  function handPanel(main, fmt, images, starters = new Set(), onPick = () => {}) {
    const panel = document.createElement('details'), total = L.size(main);
    if (total < 6) { panel.hidden = true; return panel; }
    panel.className = 'data-details test-hand';
    panel.innerHTML = '<summary>Test an opening hand</summary><div class="hand-bar"><button class="btn" data-new="5" aria-label="Deal 5 cards">Deal 5</button><button class="btn" data-new="6" aria-label="Deal 6 cards">Deal 6</button><button class="btn" data-draw disabled>Draw a card</button><span class="caption" data-hand-status role="status"></span></div><div class="ygo-grid"></div>' +
      '<div class="hand-odds" role="group" aria-label="Opening odds"><div class="odds-heading"><p data-odds role="status"></p><button class="btn" data-clear-starters hidden>Clear picks</button></div><div class="starters">' +
      [...main].map(([id, n]) => `<button data-starter="${id}" data-card="${id}" data-img="${images?.get(id) ?? id}" aria-label="${esc(nameOf(id))}, ${n} in deck" aria-pressed="${starters.has(id)}"><small>${esc(nameOf(id))}</small><img src="${IMG}cards_small/${images?.get(id) ?? id}.jpg" alt="" width="168" height="246" loading="lazy" decoding="async"><span class="ygo-qty">${n}x</span></button>`).join('') + '</div></div>';
    const odds = panel.querySelector('[data-odds]'), clear = panel.querySelector('[data-clear-starters]');
    const showOdds = () => {
      const picked = [...main].filter(([id]) => starters.has(id)), copies = L.size(new Map(picked));
      const chance = draws => `<b>${(100 * L.openingChance(total, copies, draws)).toFixed(1)}%</b> in ${draws} cards`;
      odds.innerHTML = picked.length ? `Chance to open ${picked.length === 1 ? esc(nameOf(picked[0][0])) : `any of these ${picked.length} cards`}: ${chance(5)} · ${chance(6)}` : 'Tap the cards you want to open with.';
      clear.hidden = !starters.size;
      panel.querySelectorAll('.ygo-grid [data-card]').forEach(a => a.classList.toggle('starter', starters.has(+a.dataset.card)));
    };
    panel.querySelector('.starters').onclick = e => {
      const button = e.target.closest('[data-starter]'); if (!button) return;
      const id = +button.dataset.starter, on = !starters.has(id);
      if (on) starters.add(id); else starters.delete(id);
      button.setAttribute('aria-pressed', on); showOdds(); onPick();
    };
    clear.onclick = () => {
      starters.clear(); panel.querySelectorAll('[data-starter]').forEach(b => b.setAttribute('aria-pressed', false));
      showOdds(); onPick(); panel.querySelector('[data-starter]')?.focus({ preventScroll: true });
    };
    let pile = [], held = 0; const more = panel.querySelector('[data-draw]'), grid = panel.querySelector('.ygo-grid');
    const show = () => {
      hidePeek(); const hand = pile.slice(0, held);
      grid.innerHTML = hand.map(id => item(id, fmt, '', '', images?.get(id))).join('');
      panel.querySelector('[data-hand-status]').textContent = `${held} in hand · ${pile.length - held} left`; more.disabled = held === pile.length; showOdds();
    };
    const deal = (cards = 5) => { pile = L.shuffled(main); held = cards; show(); };
    panel.querySelectorAll('[data-new]').forEach(button => button.onclick = () => deal(+button.dataset.new)); more.onclick = () => { if (held && held < pile.length) { held++; show(); } };
    showOdds(); panel.addEventListener('toggle', () => { if (panel.open && !held) deal(); });
    return panel;
  }

  // Hover preview: name, type, price and full text, placed clear of the hovered card.
  let hovered = null;
  const hidePeek = () => { hovered = null; peek.classList.remove('on'); };
  document.addEventListener('pointerover', async e => {
    if (e.pointerType === 'touch') return;
    const el = e.target.closest?.('[data-card]'); if (el === hovered) return; if (!el) return hidePeek();
    hovered = el; const c = S.byId.get(+el.dataset.card); if (!c) return hidePeek();
    const text = await texts().catch(() => ({})); if (hovered !== el || !el.isConnected) return;
    // A market row refers to one sales-report product, not the catalog's generic card price.
    const marketRow = el.hasAttribute('data-sale-price');
    const previewPrice = marketRow
      ? marketValues(marketRows(el.dataset.saleProduct, el.dataset.saleSet))
      : c.price != null ? priceLabel('Catalog estimate (USD)', money(c.price)) : '';
    const previewContext = marketRow ? '<div class="peek-sale-context">' + esc(el.dataset.saleProduct) + '<br>' + esc(el.dataset.saleSet) + '<br>' + esc(priceSnapshot().note) + '<br>Historical avg. sale: ' + esc(saleMoney(Number(el.dataset.salePrice))) + ' · ' + esc(el.dataset.salePeriod) + '</div>' : '';
    peek.innerHTML = `<div class="peek-left"><img src="${IMG}cards_small/${+el.dataset.img}.jpg" alt="" width="168" height="246" style="height:auto">${previewPrice ? `<div class="card-price">${previewPrice}</div>` : ''}</div><div class="peek-copy"><b>${esc(c.name)}</b><i>${esc(c.type)}</i>${previewContext}<p>${esc(text[c.id] || 'Card text is unavailable right now.')}</p></div>`;
    peek.classList.add('on');
    const r = el.getBoundingClientRect(), w = peek.offsetWidth, h = peek.offsetHeight, gap = 12;
    const above = r.top - h - gap, below = r.bottom + gap;
    let x = Math.min(Math.max(gap, r.left), innerWidth - w - gap), y = above;
    if (above < gap) { if (below + h <= innerHeight - gap) y = below; else { y = Math.max(gap, Math.min(r.top, innerHeight - h - gap)); x = r.right + gap + w <= innerWidth ? r.right + gap : Math.max(gap, r.left - w - gap); } }
    peek.style.left = x + 'px'; peek.style.top = y + 'px';
  });
  addEventListener('scroll', hidePeek, { passive: true });
  view.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.remove(); }, true);

  const filters = (state, label, hint, all) => `<div class="filters"><div class="field">Format<div class="seg" role="group" aria-label="Format">${[...FORMATS, ...(all ? ['All'] : [])].map(f => `<button data-fmt="${f}" aria-pressed="${f === state.fmt}">${f}</button>`).join('')}</div></div><label class="field">${label}<input type="search" id="q" placeholder="${hint}" value="${esc(state.q)}" maxlength="128"></label></div><div id="out"></div>`;
  const bind = (state, draw) => {
    const fmts = view.querySelectorAll('[data-fmt]'); fmts.forEach(b => b.onclick = () => { state.fmt = b.dataset.fmt; state.page = 0; fmts.forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); });
    $('#q').oninput = e => { state.q = e.target.value; state.page = 0; draw(); }; draw();
  };
  const pager = (state, total, per) => { const n = Math.ceil(total / per); return n > 1 ? `<div class="pager"><button class="btn" data-step="-1" ${state.page ? '' : 'disabled'}>← Previous</button><span class="caption">Page ${state.page + 1} of ${n}</span><button class="btn" data-step="1" ${state.page + 1 < n ? '' : 'disabled'}>Next →</button></div>` : ''; };
  const step = (box, state, draw) => box.querySelectorAll('[data-step]').forEach(b => b.onclick = () => { state.page += +b.dataset.step; draw(); box.scrollIntoView({ block: 'start' }); });

  const popularity = new Map();
  function popular(fmt) {
    if (!popularity.has(fmt)) {
      const seen = new Map(), copies = new Map(), ds = S.decks.filter(d => ev(d).format === fmt);
      for (const d of ds) { const mine = new Set(); for (const s of [d.main, d.extra, d.side]) for (const [id, n] of s) { mine.add(id); copies.set(id, (copies.get(id) || 0) + n); } for (const id of mine) seen.set(id, (seen.get(id) || 0) + 1); }
      popularity.set(fmt, { total: ds.length, seen, ranked: [...seen].sort((a, b) => b[1] - a[1] || copies.get(b[0]) - copies.get(a[0]) || a[0] - b[0]) });
    }
    return popularity.get(fmt);
  }
  /** Bars for how often recorded decks matched each month. Nothing when there's too little to compare. */
  function monthBars(fmt, matches) {
    const rows = L.useByMonth(S.decks, ev, S.latest, fmt, matches), top = Math.max(...rows.map(r => r.share || 0));
    if (!top || rows.filter(r => r.share != null).length < 3) return '';
    const label = r => r.share == null ? '–' : r.used && r.share < .005 ? '<1%' : Math.round(r.share * 100) + '%';
    const name = r => new Date(r.month + '-15T12:00:00').toLocaleDateString('en-US', { month: 'short' });
    return `<figure class="by-month"><figcaption class="caption">Share of recorded ${fmt} decks by month</figcaption><ol>${rows.map(r => `<li title="${r.share == null ? 'Too few decks' : `${r.used} of ${count(r.total, 'deck')}`}"><b>${esc(label(r))}</b><i style="height:${Math.round((r.share || 0) / top * 72)}px"></i><span>${name(r)}</span></li>`).join('')}</ol></figure>`;
  }
  const inPool = (c, fmt) => statusValue(c, fmt) != null;
  const EXTRA = /Fusion|Synchro|XYZ|Link/i, KINDS = { Monsters: c => /Monster/.test(c.type) && !EXTRA.test(c.type), 'Extra Deck': c => /Monster/.test(c.type) && EXTRA.test(c.type), Spells: c => /Spell/.test(c.type), Traps: c => /Trap/.test(c.type) };
  const trendsFor = new Map();
  const cardTrends = fmt => { if (!trendsFor.has(fmt)) trendsFor.set(fmt, L.cardTrends(S.decks, ev, S.latest, fmt)); return trendsFor.get(fmt); };
  const TREND = { Rising: 1, Falling: -1 };
  const SORTS = { 'Most played': null, Rising: null, Falling: null, 'Name A–Z': (a, b) => a.name.localeCompare(b.name), 'Price: high to low': (a, b) => (b.price ?? -1) - (a.price ?? -1), 'Price: low to high': (a, b) => (a.price ?? 1e9) - (b.price ?? 1e9) };
  function cards() {
    const st = S.ui.cards; set(filters(st, 'Search cards', 'Card name or ID'));
    const pick = (id, label, all, now) => `<label class="field">${label}<select id="${id}">${all.map(k => `<option${k === now ? ' selected' : ''}>${k}</option>`).join('')}</select></label>`;
    const search = $('.filters > label'), searchWrap = document.createElement('div');
    searchWrap.className = 'card-search';
    search.before(searchWrap); searchWrap.append(search);
    searchWrap.insertAdjacentHTML('beforeend', pick('search-in', 'Search in', ['Name', 'Card text'], st.searchIn));
    const syncSearch = () => { $('#q').placeholder = st.searchIn === 'Card text' ? 'e.g. draw 2 cards' : 'Card name or ID'; };
    syncSearch();
    $('.filters').insertAdjacentHTML('afterend', `<div class="refine">${pick('kind', 'Card type', ['All cards', ...Object.keys(KINDS)], st.kind)}${pick('sort', 'Sort by', Object.keys(SORTS), st.sort)}</div>`);
    const monsterKeys = ['attribute', 'race', 'scale'];
    const monsters = S.cards.filter(c => /Monster/.test(c.type));
    const unique = values => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
    const monsterPick = (key, label, values) => `<label class="field">${label}<select id="monster-${key}"><option value="">Any</option>${values.map(v => `<option value="${esc(v)}"${v === st[key] ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></label>`;
    const pointsCaps = [0, 5, 10, 15, 20, 25, 30, 50, 100];
    if (!pointsCaps.map(String).includes(st.pointsCap)) st.pointsCap = '';
    const limits = ['Forbidden', 'Limited', 'Semi-Limited', 'Unlimited'];
    if (!['', '0', '1', '2', '3'].includes(st.limit)) st.limit = '';
    $('.refine').insertAdjacentHTML('beforeend', `<label class="field format-search-filter" id="card-limit-field" hidden>Restriction<select id="card-limit"><option value="">Any</option>${limits.map((label, n) => `<option value="${n}"${st.limit === String(n) ? ' selected' : ''}>${label}</option>`).join('')}</select></label><label class="field format-search-filter" id="genesys-point-field" hidden>Max points per copy<select id="genesys-points"><option value="">Any</option>${pointsCaps.map(n => `<option value="${n}"${st.pointsCap === String(n) ? ' selected' : ''}>${n}</option>`).join('')}</select></label>`);
    $('.refine').insertAdjacentHTML('afterend', `<details class="data-details monster-filters"${st.monsterFiltersOpen ? ' open' : ''}><summary>Monster filters<span id="monster-filter-count"></span></summary><div class="refine monster-filter-fields">${monsterPick('attribute', 'Attribute', unique(monsters.map(c => c.attribute)))}${monsterPick('race', 'Monster type', unique(monsters.map(c => c.race)))}${monsterPick('scale', 'Level / Rank / Link', unique(monsters.map(L.monsterScale)))}<button class="btn" id="monster-clear" type="button">Clear filters</button></div></details>`);
    const monsterPanel = $('.monster-filters');
    const updateMonsterControls = () => {
      const unavailable = st.kind === 'Spells' || st.kind === 'Traps';
      if (unavailable) {
        for (const key of monsterKeys) { st[key] = ''; $('#monster-' + key).value = ''; }
        monsterPanel.open = false; st.monsterFiltersOpen = false;
      }
      monsterPanel.hidden = unavailable;
      const active = monsterKeys.filter(key => !!st[key]).length;
      $('#monster-filter-count').textContent = active ? ` · ${active} active` : '';
      $('#monster-clear').disabled = !active;
      return active;
    };
    monsterPanel.querySelector('summary').onclick = () => { st.monsterFiltersOpen = !monsterPanel.open; };
    monsterPanel.ontoggle = () => { if (monsterPanel.isConnected) st.monsterFiltersOpen = monsterPanel.open; };
    const results = $('#out');
    let loading = false, failed = false;
    const draw = () => {
      if (!results.isConnected) return;
      const active = updateMonsterControls(), genesys = st.fmt === 'Genesys';
      $('#genesys-point-field').hidden = !genesys;
      $('#card-limit-field').hidden = genesys;
      const cap = genesys && st.pointsCap !== '' ? Number(st.pointsCap) : null;
      const limit = !genesys && st.limit !== '' ? Number(st.limit) : null;

      const q = L.normalize(st.q), pop = popular(st.fmt), out = $('#out'), kind = KINDS[st.kind], sort = SORTS[st.sort], way = TREND[st.sort], shown = 80 * ((st.page || 0) + 1);
      const byText = st.searchIn === 'Card text', matchName = L.cardNameMatcher(st.q, S.byId, S.aliases);
      if (byText && q && !effectIndex) {
        if (failed) {
          out.innerHTML = '<p class="caption" role="status">Card text unavailable.</p><button class="btn" id="retry-text">Retry</button>';
          $('#retry-text').onclick = () => { failed = false; draw(); };
        } else {
          out.innerHTML = '<p class="caption" role="status">Loading card text…</p>';
          if (!loading) {
            loading = true;
            effects().then(() => { loading = false; draw(); }, () => { loading = false; failed = true; draw(); });
          }
        }
        return;
      }
      const mark = id => { const n = pop.seen.get(id); return n ? `<span class="usage-label">${count(n, 'deck')} · ${Math.max(1, Math.round(n / pop.total * 100))}%</span>` : ''; };
      if (!q && !kind && !sort && !way && !active && cap == null && limit == null) { out.innerHTML = `<h2 class="sub" style="margin-top:0">Most played · ${st.fmt}</h2><div class="ygo-grid">${pop.ranked.slice(0, 32).map(([id], i) => item(id, st.fmt, `<span class="ygo-rank" role="img" aria-label="Popularity rank ${i + 1}">#${i + 1}</span>`, mark(id))).join('')}</div>`; return; }
      const played = (a, b) => (pop.seen.get(b.id) || 0) - (pop.seen.get(a.id) || 0) || a.name.localeCompare(b.name);
      const trends = way && cardTrends(st.fmt), moved = c => way * (trends.get(c.id)?.change || 0);
      if (way && !trends) { out.innerHTML = `<p class="caption" role="status">Not enough recent ${st.fmt} decks.</p>`; return; }
      const f = S.cards.filter(c => (!way || moved(c) > 0) && (!q || (byText ? effectIndex.get(c.id)?.includes(q) : matchName(c))) && inPool(c, st.fmt) && (cap == null || L.matchesGenesysPoints(c, statusValue(c, st.fmt), cap)) && (limit == null || L.matchesCardLimit(statusValue(c, st.fmt), limit)) && (!kind || kind(c)) && L.matchesMonsterFilters(c, st)).sort((a, b) => way ? moved(b) - moved(a) || played(a, b) : sort ? sort(a, b) || played(a, b) : q && !byText ? (b.norm === q) - (a.norm === q) || b.norm.startsWith(q) - a.norm.startsWith(q) || played(a, b) : played(a, b));
      const part = share => share ? `${Math.max(1, Math.round(share * 100))}%` : '0%';
      const price = c => way ? `<span class="usage-label">${part(trends.get(c.id).before)} → <b class="${way > 0 ? 'up' : 'down'}">${part(trends.get(c.id).after)}</b></span>` : /^Price/.test(st.sort) ? `<span class="usage-label">${c.price != null ? money(c.price) : 'No price'}</span>` : mark(c.id);
      out.innerHTML = `<p class="caption" role="status" style="margin-bottom:14px">${f.length > shown ? `Showing ${shown} of ${f.length.toLocaleString('en-US')} cards` : f.length ? count(f.length, 'card') : `No ${st.fmt} matches. Try another search or filter.`}${/^Price/.test(st.sort) ? ' · Catalog estimates in USD' : way && f.length ? ' · Share of decks, 30 days before → latest 30 days' : ''}</p><div class="ygo-grid">${f.slice(0, shown).map(c => item(c.id, st.fmt, '', price(c))).join('')}</div>${f.length > shown ? '<div class="pager"><button class="btn" id="more">More cards</button></div>' : ''}`;
      if ($('#more')) $('#more').onclick = () => { st.page = (st.page || 0) + 1; draw(); view.querySelectorAll('#out .ygo-item')[shown]?.focus({ preventScroll: true }); };
    };
    $('#card-limit').onchange = e => { st.limit = e.target.value; st.page = 0; draw(); };
    $('#genesys-points').onchange = e => { st.pointsCap = e.target.value; st.page = 0; draw(); };
    $('#search-in').onchange = e => { st.searchIn = e.target.value; st.page = 0; failed = false; syncSearch(); draw(); };
    for (const k of ['kind', 'sort']) $('#' + k).onchange = e => { st[k] = e.target.value; st.page = 0; draw(); };
    for (const k of monsterKeys) $('#monster-' + k).onchange = e => { st[k] = e.target.value; st.page = 0; draw(); };
    $('#monster-clear').onclick = () => {
      for (const k of monsterKeys) { st[k] = ''; $('#monster-' + k).value = ''; }
      st.page = 0; draw(); $('#monster-attribute').focus({ preventScroll: true });
    };
    bind(st, draw);
  }
  const cardUsage = new Map(); // Keep the chosen format and page when returning to a card.
  async function card(id) {
    const c = S.byId.get(+id); if (!c) return missing('Card not found', 'cards', 'Card Search');
    const lv = /Link/.test(c.type) ? 'Link' : /XYZ/.test(c.type) ? 'Rank' : 'Level', stat = v => v == null || v < 0 ? '?' : v;
    const facts = [c.type, c.attribute, c.race, /Monster/.test(c.type) && c.level != null ? `${lv} ${c.level}` : '', /Monster/.test(c.type) ? `ATK ${stat(c.atk)}${lv === 'Link' ? '' : ` / DEF ${stat(c.def)}`}` : ''].filter(Boolean).join(' · ');
    const plays = d => d.main.has(c.id) || d.extra.has(c.id) || d.side.has(c.id), using = S.decks.filter(plays);
    const preferred = FORMATS.reduce((best, f) => (popular(f).seen.get(c.id) || 0) > (popular(best).seen.get(c.id) || 0) ? f : best);
    const state = cardUsage.get(c.id) || { fmt: preferred, page: 0, section: 'all', lists: { page: 0, open: false } };
    if (using.length) cardUsage.set(c.id, state);
    const returnHash = history.state?.decklabCardReturn;
    const returnRoute = typeof returnHash === 'string' ? returnHash.slice(1).split('/')[0] : '';
    const backLabels = {home:'Home', cards:'Cards', card:'Previous card', types:'Decks', type:'Deck type', deck:'Deck', events:'Events', event:'Event', market:'Market', banlist:'Lists', check:'Your deck'};
    const knownReturn = typeof returnHash === 'string' && returnHash.startsWith('#') && Object.hasOwn(backLabels, returnRoute);
    set(`<a class="btn back" href="${esc(knownReturn ? returnHash : '#cards')}">← ${knownReturn ? backLabels[returnRoute] : 'Cards'}</a><div class="card-page"><div><img src="${IMG}cards/${c.id}.jpg" alt="${esc(c.name)}" width="421" height="614"><div class="detail-price">${priceLabel('Catalog estimate (USD)', c.price != null ? money(c.price) : 'Unavailable')}</div></div>
      <div><h1>${esc(c.name)}</h1><p class="caption">${esc(facts)}</p><p class="card-text" id="t">Loading card text…</p>
      <div class="card-statuses">${FORMATS.map(f => `<div class="card-status">${f} ${badge(c, f, true) || 'Not available'}</div>`).join('')}</div>${/Token|Skill/i.test(c.type) ? '' : `<div class="links"><button class="btn" id="add-to-deck">Add to ${L.isExtra(c.type) ? 'Extra' : 'Main'} Deck</button><button class="btn" id="add-to-side">Add to Side Deck</button><a class="btn" href="#check" id="open-my-deck">Deck builder →</a></div><p class="caption" id="card-deck-note" role="status"></p>`}</div></div>
      <section id="market-card-current" hidden></section><section id="market-card-sales" hidden></section><section class="card-usage"><h2 class="sub">Tournament usage</h2>${using.length ? `<div class="seg usage-formats" role="group" aria-label="Usage format">${FORMATS.map(f => `<button data-usage-fmt="${f}" aria-pressed="${f === state.fmt}">${f}</button>`).join('')}</div>` : ''}<p id="usage-stat" class="caption" role="status"></p><div id="usage-sections"></div><details class="data-details card-tournament-lists" id="usage-list-panel" hidden${state.lists.open ? ' open' : ''}><summary>Tournament lists</summary><div id="usage-lists" class="list-target"></div></details><div id="partners"></div><div id="usage-trend"></div><h3 class="sub" id="usage-decks" hidden>Played in</h3><div id="out"></div></section>`);
    if ($('#add-to-deck')) bindCardDeck(c);
    const drawGroups = groups => {
      const out = $('#out');
      $('#usage-decks').hidden = !groups.length;
      out.innerHTML = groups.length ? typeTiles(groups.slice(state.page * 12, state.page * 12 + 12)) + pager(state, groups.length, 12) : '';
      step(out, state, () => drawGroups(groups));
    };
    const listPanel = $('#usage-list-panel'), listBox = $('#usage-lists');
    let listDecks = [];
    const drawLists = () => {
      if (!listPanel.open || listPanel.hidden) { listBox.innerHTML = ''; return; }
      const per = 8, st = state.lists;
      st.page = Math.min(st.page, Math.max(0, Math.ceil(listDecks.length / per) - 1));
      const rows = listDecks.slice(st.page * per, (st.page + 1) * per).map(d => {
        const event = ev(d);
        const quantities = ['main', 'extra', 'side'].filter(k => d[k].has(c.id)).map(k => `${sectionName(k)} ${d[k].get(c.id)}×`).join(' · ');
        return `<a class="tile row" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${esc(d.archetype === 'Unknown' ? d.player || 'Unknown player' : d.archetype)}${d.archetype !== 'Unknown' && d.player ? ' · ' + esc(d.player) : ''}</b>${esc(event.name)} · ${date(event.date)}${d.placement ? ' · ' + esc(d.placement) : ''}<br>${esc(quantities)}</span></a>`;
      }).join('');
      listBox.innerHTML = rows + pager(st, listDecks.length, per);
      listBox.querySelectorAll('[data-step]').forEach(b => b.onclick = () => {
        st.page += +b.dataset.step; drawLists();
        listBox.scrollIntoView({ block: 'start' });
        listBox.querySelector('a')?.focus({ preventScroll: true });
      });
    };
    listPanel.ontoggle = () => {
      if (!listPanel.isConnected || listPanel.hidden) return;
      state.lists.open = listPanel.open; drawLists();
    };
    const drawUsage = () => {
      const fmt = state.fmt, ds = S.decks.filter(d => ev(d).format === fmt);
      const counts = L.cardSectionUsage(c.id, ds);
      const sections = ['main', 'extra', 'side'].filter(section => counts[section]);
      if (sections.length < 2 || !counts[state.section]) state.section = 'all';
      const section = state.section, matches = section === 'all' ? plays : d => d[section].has(c.id);
      const n = counts[section], share = n && Math.round(n / ds.length * 100);
      $('#usage-stat').textContent = !using.length ? 'No recorded tournament decks use this card.' : n ? `${share || '<1'}% of recorded ${fmt} decks · ${count(n, 'deck')}${section === 'all' ? '' : ' · ' + sectionName(section)}` : ds.length ? `No recorded ${fmt} decks use this card.` : `No recorded ${fmt} deck data.`;
      const sectionBox = $('#usage-sections');
      sectionBox.innerHTML = sections.length > 1 ? `<div class="usage-sections" role="group" aria-label="Card usage by deck section">${['all', ...sections].map(k => `<button class="btn" data-usage-section="${k}" aria-pressed="${k === section}">${sectionName(k)} <b>${counts[k].toLocaleString('en-US')}</b></button>`).join('')}</div>` : sections.length ? `<p class="caption usage-section-only">${sectionName(sections[0])} Deck</p>` : '';
      sectionBox.querySelectorAll('[data-usage-section]').forEach(b => b.onclick = () => {
        state.section = b.dataset.usageSection; state.page = 0; state.lists.page = 0;
        drawUsage();
        sectionBox.querySelector(`[data-usage-section="${state.section}"]`)?.focus({ preventScroll: true });
      });
      const partners = L.playedWith(c.id, ds, 8, section);
      $('#partners').innerHTML = partners.cards.length ? `<h3 class="sub">Often played with</h3><p class="caption usage-summary">In ${count(partners.using, `${fmt} deck`)} with this card</p><div class="ygo-grid">${partners.cards.map(p => item(p.id, fmt, '', `<span class="usage-label">${Math.round(p.share * 100)}%</span>`)).join('')}</div>` : '';
      $('#usage-trend').innerHTML = n ? monthBars(fmt, matches) : '';
      const matchingDecks = ds.filter(matches);
      listDecks = matchingDecks.slice().sort((a, b) => ev(b).date.localeCompare(ev(a).date) || rank(a.placement) - rank(b.placement) || a.id - b.id);
      listPanel.hidden = !listDecks.length;
      drawLists();
      const groups = grouped(matchingDecks);
      state.page = Math.min(state.page, Math.max(0, Math.ceil(groups.length / 12) - 1));
      drawGroups(groups);
    };
    view.querySelectorAll('[data-usage-fmt]').forEach(b => b.onclick = () => {
      state.fmt = b.dataset.usageFmt; state.section = 'all'; state.page = 0; state.lists.page = 0;
      view.querySelectorAll('[data-usage-fmt]').forEach(x => x.setAttribute('aria-pressed', x === b));
      drawUsage();
    });
    drawUsage();
    if (knownReturn) $('.back').onclick = e => {
      // The return state is attached to the history entry made by an in-app card click.
      e.preventDefault();
      history.back();
    };
    const currentBox = $('#market-card-current');
    const marketReady = currentPrices().then(p => {
      if (!currentBox.isConnected || !p) return;
      const rows = p.rows.filter(r => r.card_id === c.id);
      if (!rows.length) return;
      const snapshot = priceSnapshot();
      const byName = new Map([[c.norm, c.id]]);
      currentBox.innerHTML = `<h2 class="sub">Market prices</h2><p class="caption market-snapshot">${esc(snapshot.note)} · USD · Matched printings</p><ul class="card-sales current-sales">${rows.map(r => {
        const product = marketProduct(r.product_name, byName);
        const variant = product.id !== c.id ? r.product_name : product.print;
        const meta = [r.number, r.rarity, r.edition, variant && priceNorm(variant) !== priceNorm(r.rarity) ? variant : ''].filter(Boolean);
        return `<li data-product-id="${Number(r.product_id)}"><span><b>${esc(r.set_name)}</b><small>${meta.map(esc).join(' · ')}</small>${productLink(r)}</span><strong aria-label="${esc(snapshot.label)}: ${esc(marketMoney(r.market_price))}">${esc(marketMoney(r.market_price))}</strong></li>`;
      }).join('')}</ul>${pricesAbout()}`;
      currentBox.hidden = false;
    });
    const salesBox = $('#market-card-sales');
    const salesReady = home().then(({ market: m }) => {
      if (!salesBox.isConnected) return;
      const byName = new Map(S.cards.map(c => [c.norm, c.id]));
      const rows = m.bands.flatMap(b => b.cards).filter(([, full]) => marketProduct(full, byName).id === c.id);
      if (!rows.length) return;
      salesBox.innerHTML = `<details class="data-details sales-details"><summary>Historical sales</summary><p class="caption">Average sale · ${esc(m.period)} · USD (not current offers)</p><ul class="card-sales">${rows.map(([, full, setName, price]) => `<li><span><b>${esc(setName)}</b>${marketProduct(full, byName).print ? '<small>' + esc(marketProduct(full, byName).print) + '</small>' : ''}</span><strong>${esc(saleMoney(price))}</strong></li>`).join('')}</ul><a class="btn" href="#market">Sales rankings →</a></details>`;
      salesBox.hidden = false;
    }).catch(() => {}); // Catalog details remain usable if rankings are unavailable.
    const t = $('#t'); try { t.textContent = (await texts())[c.id] || 'No card text recorded.'; } catch (_) { t.textContent = 'Card text could not be loaded.'; }
    await Promise.allSettled([marketReady, salesReady]);
  }

  /* ---- restriction and point lists ---- */
  const FORMAT_SOURCES = {
    TCG: ['https://www.yugioh-card.com/en/limited/', 'https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/tcg/current.vector.json'],
    OCG: ['https://www.yugioh-card.com/japan/event/limitregulation/', 'https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/ocg/current.vector.json'],
    Genesys: ['https://www.yugioh-card.com/en/genesys/', 'https://ygoprodeck.com/']
  };
  function banlist() {
    const st = S.ui.banlist;
    set(`<h1 class="sub banlist-title">Ban Lists</h1><div class="filters banlist-filters"><div class="seg" role="group" aria-label="Format">${FORMATS.map(f => `<button data-fmt="${f}" aria-pressed="${f === st.fmt}">${f}</button>`).join('')}</div><input type="search" id="q" aria-label="Search lists" placeholder="Card name or ID" value="${esc(st.q)}" maxlength="128"></div><div id="out"></div>`);
    bind(st, () => {
      const out = $('#out'), fmt = st.fmt, source = S.formatLists?.formats?.[fmt];
      const [official, feed] = FORMAT_SOURCES[fmt];
      const officialLink = fmt === 'Genesys' && source?.effective === '2026-12-21' ?
        'https://yugiohblog.konami.com/2026/genesys/december-genesys-points-update/' :
        fmt === 'OCG' && source?.effective ? official + '?list=' + source.effective.slice(0,7).replace('-', '') : official;
      const links = `<a href="${officialLink}" target="_blank" rel="noopener">Official list ↗</a> · <a href="${feed}" target="_blank" rel="noopener">${fmt === 'Genesys' ? 'YGOPRODeck' : 'YAML Yugi'} ↗</a>`;
      if (!source || !S.formatLimits?.[fmt]) {
        out.innerHTML = `<p class="caption">List snapshot unavailable. ${links}</p>`; return;
      }
      const matchName = L.cardNameMatcher(st.q, S.byId, S.aliases), labels = ['Forbidden', 'Limited', 'Semi-Limited'], groups = new Map();
      const rows = source.rows.filter(([id]) => S.byId.has(id));
      const missing = source.rows.length - rows.length;
      for (const [id, val] of rows) {
        if (!matchName(S.byId.get(id))) continue;
        if (!groups.has(val)) groups.set(val, []);
        groups.get(val).push(id);
      }
      const effective = source.effective ? 'Effective ' + date(source.effective) : 'Effective date not verified';
      const checked = fmt === 'Genesys' ? 'Provider ' + date(source.provider_date) : 'Checked ' + date(source.checked) + ' UTC';
      const typeLabels = ['Spells', 'Traps', 'Effect Monsters', 'Fusion Monsters', 'Synchro', 'Xyz', 'Link', 'Other'];
      // Main Deck normal, ritual, and pendulum monsters belong with Effect Monsters.
      const typeOrder = [2, 3, 4, 5, 6, 0, 1, 7], limitOrder = [1, 2, 0];
      const groupLabel = val => fmt === 'Genesys' ? count(val, 'point') : labels[val];
      const groupId = val => 'list-group-' + val;
      const typeId = (val, kind) => groupId(val) + '-type-' + kind;
      const jumpButton = (target, label) => `<button class="list-jump" data-list-jump="${target}">${label}</button>`;
      const ordered = [...groups].sort((a,b) => fmt === 'Genesys' ? b[0] - a[0] : limitOrder.indexOf(a[0]) - limitOrder.indexOf(b[0]));
      const groupNav = fmt === 'Genesys'
        ? `<select class="list-point-picker" aria-label="Jump to point group"><option value="">Jump to points</option>${ordered.map(([val]) => `<option value="${groupId(val)}">${groupLabel(val)}</option>`).join('')}</select>`
        : `<div class="list-jumps list-limit-jumps" role="group" aria-label="Jump to restriction">${ordered.map(([val]) => jumpButton(groupId(val), groupLabel(val))).join('')}</div>`;
      out.innerHTML = `<details class="list-about"><summary>${source.effective ? esc(date(source.effective)) : 'Date unverified'} · ${count(source.rows.length, 'card')} <span>Sources</span></summary><p class="caption">${esc(effective)} · ${esc(checked)}<br>${links}${fmt === 'Genesys' ? '<br>Positive points only; Links and Pendulums excluded.' : ''}</p></details>${missing ? '<p class="caption">Art unavailable for ' + count(missing, 'card') + '. See sources.</p>' : ''}${ordered.length ? groupNav + ordered.map(([val, ids]) => {
        const byType = new Map();
        for (const id of ids) {
          const kind = L.listTypeRank(S.byId.get(id)?.type);
          if (!byType.has(kind)) byType.set(kind, []);
          byType.get(kind).push(id);
        }
        const kinds = typeOrder.filter(kind => byType.has(kind));
        return `<section class="banlist-group" data-limit="${val}" aria-labelledby="${groupId(val)}"><h2 class="sub list-target" id="${groupId(val)}" tabindex="-1">${groupLabel(val)} <small>${ids.length}</small></h2><div class="list-jumps list-type-jumps" role="group" aria-label="Jump within ${groupLabel(val)}">${kinds.map(kind => jumpButton(typeId(val, kind), typeLabels[kind].replace(' Monsters', ''))).join('')}</div>${kinds.map(kind => {
          const cards = byType.get(kind).sort((a,b) => nameOf(a).localeCompare(nameOf(b), 'en', {sensitivity:'base'}) || a-b);
          return `<section class="banlist-type" data-kind="${kind}" aria-labelledby="${typeId(val, kind)}"><h3 class="list-target" id="${typeId(val, kind)}" tabindex="-1">${typeLabels[kind]} <small>${cards.length}</small></h3><div class="ygo-grid">${cards.map(id => item(id, fmt, '')).join('')}</div></section>`;
        }).join('')}</section>`;
      }).join('') : '<p class="caption" role="status">No matching cards.</p>'}`;
      const jump = target => {
        const heading = document.getElementById(target);
        if (!heading || !out.contains(heading)) return;
        hidePeek();
        heading.focus({preventScroll:true});
        // Account for the actual sticky navigation height, even with mobile Safari's dynamic bars.
        const bar = document.querySelector('.topbar').getBoundingClientRect();
        scrollTo({top: Math.max(0, scrollY + heading.getBoundingClientRect().top - Math.max(0, bar.bottom) - 12), behavior: 'auto'});
      };
      out.querySelectorAll('[data-list-jump]').forEach(b => b.onclick = () => jump(b.dataset.listJump));
      const picker = out.querySelector('.list-point-picker');
      if (picker) picker.onchange = () => { if (picker.value) jump(picker.value); picker.value = ''; };
      out.querySelectorAll('.ygo-item').forEach(a => a.title = nameOf(+a.dataset.card));
    });
  }

  /* ---- deck types ---- */
  const typeHref = (a, f) => `#type/${f}/${encodeURIComponent(a)}`;
  function grouped(ds) {
    const g = new Map(); for (const d of ds) { if (d.archetype === 'Unknown') continue; const k = ev(d).format + '/' + d.archetype; if (!g.has(k)) g.set(k, []); g.get(k).push(d); }
    return [...g.values()].sort((a, b) => b.length - a.length || a[0].archetype.localeCompare(b[0].archetype));
  }
  const deckPrice = d => d.price === undefined ? d.price = L.deckPrice(d, S.byId) : d.price;
  const lowest = ds => ds.reduce((least, d) => Math.min(least, deckPrice(d) ?? Infinity), Infinity);
  const dollars = n => '$' + Math.round(n).toLocaleString('en-US');
  const daysBeforeLatest = days => new Date(new Date(S.latest + 'T12:00:00Z') - days * 864e5).toISOString().slice(0, 10);
  const monthStart = () => daysBeforeLatest(30);
  const sortPick = (sort, choices) => `<label class="sort-pick">Sort by<select id="sort">${choices.map(([value, label]) => `<option value="${value}"${sort === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>`;
  const typeTiles = (gs, stats, prices = stats) => `<div class="tiles">${gs.map(ds => { const f = ev(ds[0]).format, won = stats ? L.wins(ds) : 0, pic = ds.find(d => d.tileArt); return `<a class="tile type" href="${typeHref(ds[0].archetype, f)}"${art(pic?.tileArt)}><span><b>${esc(ds[0].archetype)}</b>${f === 'TCG' ? '' : f + ' · '}${count(ds.length, 'deck')}${prices && lowest(ds) < Infinity ? ` · <span class="nowrap">from ${dollars(lowest(ds))}</span>` : ''}${won ? `<i class="won">${count(won, 'win')}</i>` : ''}</span></a>`; }).join('')}</div>`;
  function types() {
    const st = S.ui.types, periods = [['30', '30 days'], ['90', '90 days'], ['all', 'All recorded']];
    if (!periods.some(([key]) => key === st.period)) st.period = '30';
    const first = S.decks.reduce((m, d) => ev(d).date < m ? ev(d).date : m, S.latest);
    set(filters(st, 'Archetype', 'Search decks', true));
    const trends = document.createElement('details');
    trends.className = 'data-details deck-compare deck-trends';
    trends.innerHTML = '<summary>Deck trends</summary><div id="deck-trends"></div>';
    $('.filters').after(trends);
    trends.insertAdjacentHTML('beforebegin', '<div class="links type-links"><a class="btn" href="#check">Build or check a deck</a><a class="btn" href="#owned">Decks I can build</a></div>');
    $('#out').insertAdjacentHTML('beforebegin', `<div class="list-head type-range-head"><p class="caption" id="type-window"></p><div class="type-range-controls"><label class="sort-pick">Period<select id="type-period">${periods.map(([key, label]) => `<option value="${key}"${key === st.period ? ' selected' : ''}>${label}</option>`).join('')}</select></label>${sortPick(st.sort, [['', 'Most played'], ['wins', 'Most wins'], ['price', 'Lowest price']])}</div></div>`);
    let shownFormat = null;
    const renderTrends = () => {
      if (!trends.open || shownFormat === st.fmt) return;
      shownFormat = st.fmt;
      const result = L.deckTrends(S.decks, ev, S.latest, st.fmt), box = trends.querySelector('#deck-trends');
      const period = (label, p) => `<span><b>${label}</b> ${date(p.start)} – ${date(p.end)} · ${count(p.total, 'deck')}</span>`;
      const dates = result.recent ? `<p class="caption trend-periods">${period('Prior:', result.prior)}${period('Recent:', result.recent)}</p>` : '';
      if (result.reason) { box.innerHTML = dates + '<p class="caption">' + esc(result.reason) + '</p>'; return; }
      const signed = n => Math.abs(n) < .05 ? (n > 0 ? '+&lt;0.1' : '−&lt;0.1') : (n > 0 ? '+' : '−') + Math.abs(n).toFixed(1);
      const rows = (title, list, kind) => `<div class="compare-group"><h3>${title}</h3>${list.length ? '<ul>' + list.map(r => `<li><a href="${typeHref(r.archetype, st.fmt)}">${esc(r.archetype)}<small>${r.before} → ${r.after} decks · ${r.beforeShare.toFixed(1)}% → ${r.afterShare.toFixed(1)}%</small></a><span class="trend-${kind}"><b>${signed(r.change)} pp</b></span></li>`).join('') + '</ul>' : '<p class="caption">No qualifying changes.</p>'}</div>`;
      box.innerHTML = dates + `<div class="compare-grid">${rows('Gaining share', result.rising, 'up')}${rows('Losing share', result.falling, 'down')}</div><p class="caption">Recorded ${esc(st.fmt)} deck shares, prior → recent. Unknown archetypes count in totals. At least 3 lists across periods; up to 5 each. pp = percentage points. Historical data, not live.</p>`;
    };
    trends.addEventListener('toggle', renderTrends);
    bind(st, function draw() {
      renderTrends();
      const q = L.normalize(st.q), out = $('#out'), recent = st.period === '30';
      const since = st.period === 'all' ? first : daysBeforeLatest(+st.period);
      $('#type-window').textContent = `${date(since)} – ${date(S.latest)}${recent ? ' · Estimated prices' : ''}`;
      // Only the recent window advertises prices; older lists may no longer be legal.
      const sort = $('#sort'), option = sort.querySelector('[value="price"]');
      option.hidden = option.disabled = !recent;
      if (!recent && st.sort === 'price') st.sort = '';
      sort.value = st.sort;
      const gs = grouped(S.decks.filter(d => ev(d).date >= since && (st.fmt === 'All' || ev(d).format === st.fmt) && L.normalize(d.archetype).includes(q)));
      if (st.sort === 'wins') gs.sort((a, b) => L.wins(b) - L.wins(a)); // ties stay in most played order
      if (st.sort === 'price') gs.sort((a, b) => (lowest(a) === lowest(b) ? 0 : lowest(a) - lowest(b)));
      sort.onchange = e => { st.sort = e.target.value; st.page = 0; draw(); };
      $('#type-period').onchange = e => { st.period = e.target.value; st.page = 0; draw(); };
      st.page = Math.min(st.page, Math.max(0, Math.ceil(gs.length / 24) - 1));
      out.innerHTML = (gs.length ? typeTiles(gs.slice(st.page * 24, st.page * 24 + 24), true, recent) + pager(st, gs.length, 24) : '<p class="caption">No deck types match your filters.</p>'); step(out, st, draw);
    });
  }
  /** Monsters, spells and traps in a Main Deck, as a bar. */
  const mixBar = main => { const mix = L.typeMix(main, S.byId); return mix.length ? `<div class="deck-mix"><div aria-hidden="true">${mix.map(([k, n]) => `<i class="${k}" style="flex-grow:${n}"></i>`).join('')}</div><p>${mix.map(([k, n]) => `<span class="${k}">${count(n, k)}</span>`).join(' ')}</p></div>` : ''; };
  /** What a deck type's newest lists play more and less of. Nothing when they haven't moved. */
  function cardMoves(ds) {
    const moved = L.cardChanges(ds, nameOf); if (!moved || !moved.more.length && !moved.less.length) return '';
    const pct = n => Math.round(n * 100) + '%';
    const group = (title, rows) => rows.length ? `<div class="compare-group"><h4>${title}</h4><ul>${rows.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}">${esc(nameOf(r.id))}</a><span>${pct(r.before)} → <b>${pct(r.after)}</b></span></li>`).join('')}</ul></div>` : '';
    return `<section class="card-moves"><h3 class="sub">What’s changing</h3><p class="caption">Newest ${moved.lists} lists (${date(ev(ds[moved.lists - 1]).date)} – ${date(ev(ds[0]).date)}), compared with the ${moved.lists} before</p><div class="compare-grid">${group('Played more', moved.more)}${group('Played less', moved.less)}</div></section>`;
  }
  /* Deck types you follow, kept in this browser. */
  const FOLLOW_KEY = 'decklab-follows';
  const follows = () => { try { return L.readFollows(localStorage.getItem(FOLLOW_KEY)); } catch (_) { return []; } };
  const storeFollows = list => { try { localStorage.setItem(FOLLOW_KEY, JSON.stringify(list)); return true; } catch (_) { return false; } };
  const decksOf = key => { const i = key.indexOf('/'), fmt = key.slice(0, i), name = key.slice(i + 1); return S.decks.filter(d => ev(d).format === fmt && d.archetype === name).sort((a, b) => ev(b).date.localeCompare(ev(a).date) || b.id - a.id); };
  function followedTiles() {
    const rows = follows().map(f => ({ ...f, ds: decksOf(f.key) })).filter(f => f.ds.length);
    return rows.length ? `<div class="home-head"><h2>Following</h2></div><div class="tiles">${rows.map(({ ds, seen }) => {
      const [d] = ds, { format, name } = ev(d), fresh = ds.filter(x => x.id > seen).length;
      return `<a class="tile" href="${typeHref(d.archetype, format)}"${art(ds.find(x => x.tileArt)?.tileArt)}><span>${fresh ? `<i class="fresh">${fresh} new</i>` : ''}<b>${esc(d.archetype)}</b>${format === 'TCG' ? '' : format + ' · '}${d.placement ? esc(d.placement) + ' · ' : ''}${esc(name)}<br>${date(ev(d).date)}</span></a>`;
    }).join('')}</div>` : '';
  }
  function followButton(key, ds) {
    const button = $('#follow'), seen = L.newestId(ds);
    const show = () => { const on = follows().some(f => f.key === key); button.textContent = on ? '★ Following' : '☆ Follow'; button.classList.toggle('on', on); };
    // Opening the page is seeing what's new.
    if (follows().some(f => f.key === key && f.seen < seen)) storeFollows(follows().map(f => f.key === key ? { key, seen } : f));
    button.onclick = () => { if (storeFollows(L.toggleFollow(follows(), key, seen))) show(); else button.textContent = "Couldn't save"; };
    show();
  }
  const typeState = new Map(); // Keep each deck type's search, order and page when returning.
  function type(arg) {
    const i = arg.indexOf('/'), fmt = arg.slice(0, i), name = arg.slice(i + 1);
    const ds = decksOf(arg);
    if (!ds.length) return missing('Deck type not found', 'types', 'Deck Types');
    const cap = id => { const c = S.byId.get(id), n = statusValue(c, fmt); if (fmt === 'Genesys') return !c || n == null || /Link|Pendulum|Token/.test(c.type) ? 0 : 3; return n ?? 3; };
    const s = L.sampleDeck(ds, cap, nameOf), title = esc(name) + (fmt === 'TCG' ? '' : ' · ' + fmt), state = typeState.get(arg) || { page: 0, sort: S.ui.types.sort, q: '' };
    typeState.set(arg, state);
    // Older lists can hold cards that are banned now, so only this month's are ranked by price.
    const since = monthStart(), cheap = ds.filter(d => ev(d).date >= since && deckPrice(d) != null).sort((a, b) => deckPrice(a) - deckPrice(b));
    if (!cheap.length && state.sort === 'price') state.sort = '';
    const best = [...ds].sort((a, b) => rank(a.placement) - rank(b.placement));
    const use = L.cardShares(ds, s, cap, nameOf), ydk = s ? L.formatYdk([[...s.main].flat(), [...s.extra].flat(), []], S.byId, S.aliases).text : null;
    const sec = (label, m, key) => m.size ? `<div class="sample-section"><div class="sample-label">${label}<span>${L.size(m)} cards</span></div>${key === 'main' ? mixBar(m) : ''}${deckGrid(m, fmt, null, use?.shares[key])}</div>` : '';
    const more = (label, cards) => cards?.length ? `<div class="sample-section"><div class="sample-label">${label}</div>${deckGrid(cards.map(c => [c.id, c.typical]), fmt, null, new Map(cards.map(c => [c.id, c.usage])))}</div>` : '';
    set(`<div class="type-top"><a class="btn back" href="#types">← Decks</a><button class="btn" id="follow" aria-live="polite"></button></div>${s ? `<section class="sample-deck"><div class="sample-top"><h2>${title}</h2><div class="sample-info">Avg. main · ${Math.floor(s.average + .5)}</div></div><div class="sample-bar"><p class="caption">${use ? `% of ${s.lists} lists that play each card` : `Common cards across ${count(s.lists, 'list')}`}</p>${ydk ? '<button class="btn" id="edit-copy">Edit a copy</button>' : ''}</div>${sec('Main Deck', s.main, 'main')}${sec('Extra Deck', s.extra, 'extra')}${more('Also played', use?.others)}${more('Side Deck picks', use?.side)}</section>` : `<h2 class="sub">${title}</h2>`}${cardMoves(ds)}${monthBars(fmt, d => d.archetype === name)}<div class="list-head"><h3 class="sub">Tournament decks</h3>${ds.length > 1 ? sortPick(state.sort, [['', 'Newest'], ['wins', 'Best finish'], ...(cheap.length ? [['price', 'Lowest price']] : [])]) : ''}</div>${ds.length > 1 ? `<label class="field event-find"><input type="search" id="type-find" aria-label="Find a tournament deck" placeholder="Player, event or card" value="${esc(state.q)}" maxlength="128" autocomplete="off"></label><p class="caption" id="type-matches" role="status"></p>` : ''}<div id="out"></div>`);
    followButton(arg, ds);
    if (ydk) $('#edit-copy').onclick = () => editCopy(ydk, fmt);
    const draw = () => {
      const byPrice = cheap.length && state.sort === 'price', base = byPrice ? cheap : state.sort === 'wins' ? best : ds;
      const q = L.normalize(state.q), list = q ? base.filter(L.deckSearchMatcher(state.q, S.byId, S.aliases)) : base;
      const matches = $('#type-matches');
      if (matches) matches.textContent = q ? list.length ? `${list.length} of ${base.length} decks` : 'No matching decks.' : '';
      state.page = Math.min(state.page, Math.max(0, Math.ceil(list.length / 12) - 1));
      $('#out').innerHTML = (byPrice ? `<p class="caption">${date(since)} – ${date(S.latest)} · Estimated, Side Deck included</p>` : '') + `<div class="tiles">${list.slice(state.page * 12, state.page * 12 + 12).map(d => `<a class="tile" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${byPrice ? `${dollars(deckPrice(d))} · ` : ''}${esc(d.player || 'Unknown player')}</b>${esc(d.placement || '')}${d.placement ? ' · ' : ''}${esc(ev(d).name)}<br>${date(ev(d).date)}</span></a>`).join('')}</div>` + pager(state, list.length, 12);
      step($('#out'), state, draw);
    };
    if ($('#sort')) $('#sort').onchange = e => { state.sort = e.target.value; state.page = 0; draw(); };
    if ($('#type-find')) $('#type-find').oninput = e => { state.q = e.target.value; state.page = 0; hidePeek(); draw(); };
    draw();
  }
  function downloadText(text, filename, type = 'application/octet-stream') {
    // Safari can append .txt to text/plain downloads despite the .ydk filename.
    // Generic binary MIME preserves the requested extension; bytes remain YDK text.
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([text], { type }));
    a.href = url; a.download = filename;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  // Compare a recorded or current list with a saved local list without changing either.
  const savedComparisons = new Map();
  function savedComparison(d, fmt, draft = null) {
    const choices = myDecks().filter(x => x.fmt === fmt && (!draft || x.name !== draft.name || x.q !== draft.q));
    if (!choices.length) return null;
    const key = draft ? 'draft:' + fmt : d.id;
    const state = savedComparisons.get(key) || { open: false, name: '' };
    savedComparisons.set(key, state);
    const panel = document.createElement('details');
    panel.className = 'data-details saved-compare' + (draft ? ' draft-compare' : '');
    panel.innerHTML = `<summary>${draft ? 'Compare with saved deck' : 'Compare with my deck'}</summary><label class="field">Saved deck<select>${choices.map((x, i) => `<option value="${i}">${esc(x.name)}</option>`).join('')}</select></label><div id="saved-diff" role="status"></div>`;
    const select = panel.querySelector('select'), result = panel.querySelector('#saved-diff');
    select.value = String(Math.max(0, choices.findIndex(x => x.name === state.name)));
    const render = () => {
      hidePeek();
      const choice = choices[+select.value];
      state.name = choice.name;
      const mine = L.parseDeck(choice.q, S.byId, S.aliases, deckCardNames());
      if (!L.formatParsedDeck(mine, S.byId, S.aliases).text) {
        result.innerHTML = '<p class="caption">Fix the saved list before comparing.</p>'; return;
      }
      const parts = L.sectionDiff(mine, d).filter(p => p.mine.size || p.theirs.size);
      const rows = (title, cards) => `<div class="compare-group"><h4>${title} · ${L.size(cards)}</h4>${cards.size ? '<ul>' + [...cards].map(([id, n]) => `<li data-diff-card="${id}"><a href="#card/${id}" data-card="${id}" data-img="${id}">${esc(nameOf(id))}</a><span>${n}×</span></li>`).join('') + '</ul>' : ''}</div>`;
      result.innerHTML = parts.length ? parts.map(({ section, mine, theirs }) => `<section class="saved-diff-part" data-section="${section}"><h3>${sectionName(section)} Deck</h3><div class="compare-grid">${rows(draft ? 'More in saved' : 'More in yours', mine)}${rows(draft ? 'More in current' : 'More in this deck', theirs)}</div></section>`).join('') : '<p class="caption">Same cards and copy counts in every section.</p>';
    };
    select.onchange = render;
    panel.addEventListener('toggle', () => {
      if (!panel.isConnected) return;
      state.open = panel.open;
      if (panel.open) render();
    });
    if (state.open) { panel.open = true; render(); }
    return panel;
  }
  function deck(id) {
    const d = S.decks.find(x => x.id === +id); if (!d) return missing('Deck not found', 'types', 'Deck Types');
    const e = ev(d), all = [d.main, d.extra, d.side].flatMap(m => [...m]); let total = 0, priced = 0, copies = 0, points = 0, partial = false;
    for (const [i, n] of all) { const c = S.byId.get(i); copies += n; if (c?.price != null) { total += c.price * n; priced += n; } const p = statusValue(c, 'Genesys'); if (p != null) points += p * n; else partial = true; }
    const ydk = L.formatYdk(d.rawParts, S.byId, S.aliases);
    const pill = (k, v) => v ? `<span><b>${k}:</b> ${esc(v)}</span>` : '', sec = (label, m) => m.size ? `<section class="deck-section"><h3 class="section-heading">${label} · ${L.size(m)} cards</h3>${m === d.main ? mixBar(m) : ''}${deckGrid(m, e.format, d.images)}</section>` : '';
    const returnHash = history.state?.decklabDeckReturn;
    const returnRoute = typeof returnHash === 'string' ? returnHash.slice(1).split('/')[0] : '';
    const backLabels = { home: 'Home', types: 'Decks', type: 'Deck type', events: 'Events', event: 'Tournament', owned: 'Decks I can build', deck: 'Previous deck', card: 'Card' };
    const knownReturn = typeof returnHash === 'string' && returnHash.startsWith('#') && Object.hasOwn(backLabels, returnRoute);
    set(`<a class="btn back" href="${esc(knownReturn ? returnHash : '#event/' + d.event)}">← ${knownReturn ? backLabels[returnRoute] : 'Tournament'}</a><div class="deck-header"${art(d.headArt)}><h2>${esc(d.player || 'Unknown player')} — ${esc(d.archetype)} · ${e.format}</h2>
      <div class="deck-meta">${pill('Event', e.name)}${pill('Date', date(e.date))}${pill('Placement', d.placement)}${e.format === 'Genesys' ? pill('Genesys points', points + (partial ? ' (partial)' : '')) : ''}${pill('Catalog estimate (USD)', priced ? money(total) + (priced < copies ? ' (partial)' : '') : 'Unavailable')}</div>
      <div class="links"><a class="btn" href="${typeHref(d.archetype, e.format)}">Similar decks</a>${d.url ? `<a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">YGOPRODeck ↗</a>` : ''}${ydk.text ? '<button class="btn" id="edit-copy">Edit a copy</button>' : ''}<button class="btn" id="copy">Copy decklist</button><button class="btn" id="ydk"${ydk.text ? '' : ' disabled aria-describedby="ydk-note"'}>Download .ydk</button><button class="btn" id="print">Print list</button></div>${ydk.text ? '' : '<p class="caption" id="ydk-note">Download unavailable: ' + esc(ydk.reason) + '.</p>'}</div>${sec('Main Deck', d.main)}${sec('Extra Deck', d.extra)}${sec('Side Deck', d.side)}`);
    if (knownReturn) $('.back').onclick = event => { event.preventDefault(); history.back(); };
    paper = { deck: d, title: d.archetype === 'Unknown' ? d.player || 'Deck list' : d.archetype, details: [d.player, d.placement, e.name, date(e.date), e.format].filter(Boolean).join(' · ') };
    $('#print').onclick = () => print();
    const compare = document.createElement('details');
    compare.className = 'data-details deck-compare';
    compare.innerHTML = '<summary>Compare similar decks</summary><div id="peer-compare"></div>';
    $('.deck-header').after(compare);
    if (ydk.text) $('.deck-header').after(handPanel(d.main, e.format, d.images));
    if (ydk.text) {
      const comparison = savedComparison(d, e.format);
      if (comparison) $('.deck-header').after(comparison);
    }
    $('.deck-header').after(needPanel(d, e.format, !!ydk.text));
    compare.addEventListener('toggle', () => {
      if (!compare.open || compare.dataset.ready) return;
      compare.dataset.ready = 'true';
      const result = L.compareDecks(d, S.decks, ev, x => !!L.formatYdk(x.rawParts, S.byId, S.aliases).text, nameOf);
      const box = compare.querySelector('#peer-compare');
      if (result.reason) { box.innerHTML = '<p class="caption">' + esc(result.reason) + '</p>'; return; }
      const sectionLabel = {main: 'Main', extra: 'Extra', side: 'Side'};
      const rows = (title, items, empty, own) => `<div class="compare-group"><h3>${title}</h3>${items.length ? '<ul>' + items.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}">${esc(nameOf(r.id))}<small>${sectionLabel[r.section]}${own ? ' · ' + r.copies + (r.copies === 1 ? ' copy' : ' copies') + ' here' : ''}</small></a><span><b>${r.lists}/${result.count} · ${Math.round(r.lists * 100 / result.count)}%</b>${r.typical ? '<small>Typical: ' + r.typical + '</small>' : ''}</span></li>`).join('') + '</ul>' : '<p class="caption">' + empty + '</p>'}</div>`;
      box.innerHTML = `<p class="caption peer-cohort">${result.count} other ${esc(e.format)} decks · ${date(result.first)} – ${date(result.last)}<br>Same archetype, prior 90 days through this event · 40–60 main, up to 15 extra/side, verified IDs.</p><div class="compare-grid">${rows('Common cards absent (≥60%)', result.missing, 'No common cards absent.', false)}${rows('Uncommon picks (≤20%)', result.uncommon, 'No uncommon picks.', true)}</div><p class="caption">Up to 6 per group, compared by section. Typical = most frequent copy count among peers using the card. Historical comparison, not advice or legality.</p>`;
    });
    const parts = [['Main Deck', d.main], ['Extra Deck', d.extra], ['Side Deck', d.side]], list = parts.filter(p => p[1].size).map(([label, m]) => `${label} (${L.size(m)})\n` + [...m].map(([i, n]) => `${n} ${nameOf(i)}`).join('\n')).join('\n\n');
    $('#copy').onclick = async e => { const b = e.currentTarget; try { await navigator.clipboard.writeText(list); b.textContent = 'Copied'; } catch (_) { b.textContent = 'Copy failed'; } setTimeout(() => { b.textContent = 'Copy decklist'; }, 2000); };
    if (ydk.text) $('#edit-copy').onclick = () => editCopy(ydk.text, e.format);
    $('#ydk').onclick = () => {
      if (!ydk.text) return;
      downloadText(ydk.text, L.ydkFilename(d.archetype, d.player, d.id));
    };
  }

  /* ---- check your own deck: read and checked in this browser, never sent anywhere ---- */
  const DECK_KEY = 'decklab-deck', DRAFT_META = 'decklab-draft-meta', DECKS_KEY = 'decklab-decks', deckHistory = [], deckFuture = [];
  // Keep history in this tab only. Store the exact input, not a re-serialized list.
  function rememberDraft(stack) {
    const { q, fmt, editing, inputError, name } = S.ui.check;
    if (inputError) return;
    stack.push({ q, fmt, editing, name, inputError: false, starters: [...myStarters] });
    if (stack.length > 20) stack.shift();
  }
  function discardRedo() {
    deckFuture.length = 0;
    const redo = $('#redo'); if (redo) redo.hidden = true;
  }
  function rememberDeck() {
    discardRedo(); rememberDraft(deckHistory);
  }
  const keepDeck = () => {
    const { q, fmt, name } = S.ui.check;
    // Keep the original text key compatible with older visits. Match the metadata
    // to that exact text, so an older tab cannot associate a new draft with it.
    try { localStorage.setItem(DECK_KEY, q); localStorage.setItem(DRAFT_META, JSON.stringify({ q, fmt, name })); } catch (_) {}
  };
  // Read again each time, so two open tabs don't drop each other's decks.
  const myDecks = () => { try { return L.readDecks(localStorage.getItem(DECKS_KEY)); } catch (_) { return []; } };
  const storeDecks = decks => { try { localStorage.setItem(DECKS_KEY, JSON.stringify(decks)); return true; } catch (_) { return false; } };
  /** Another deck may take this one's place: it's empty, saved, or you said so. */
  const mayReplace = (q, fmt) => {
    const st = S.ui.check;
    return !st.q.trim() || st.q === q && st.fmt === fmt || myDecks().some(d => d.q === st.q && d.fmt === st.fmt) || confirm('Replace the deck you already have?');
  };
  const deckCardNames = () => new Map(S.cards.filter(c => c.type !== 'Token').map(c => [c.norm, c.id]));
  /** Make a tournament or shared deck your own and open it for editing. */
  function editCopy(text, fmt) {
    if (typeof text !== 'string' || !text.trim()) return;
    const st = S.ui.check;
    if (!mayReplace(text, fmt)) return;
    rememberDeck(); myStarters.clear(); Object.assign(st, { q: text, fmt, name: '', editing: true, inputError: false }); keepDeck(); scrolls.delete('#check'); location.hash = '#check';
  }
  const copiesIn = (deck, id) => ['main', 'extra', 'side'].reduce((n, k) => n + (deck[k].get(id) || 0), 0);
  function bindCardDeck(c) {
    const st = S.ui.check, byName = deckCardNames(), note = $('#card-deck-note'), viewDeck = $('#open-my-deck');
    const main = $('#add-to-deck'), side = $('#add-to-side');
    const read = () => L.parseDeck(st.q, S.byId, S.aliases, byName);
    const update = (deck, added = false) => {
      const n = copiesIn(deck, c.id), invalid = st.inputError || deck.unknown.length;
      main.disabled = side.disabled = !!invalid || n >= 3;
      note.textContent = invalid ? 'Fix unrecognized deck text first.' : `${added ? 'Added · ' : ''}${n} of 3 in your deck`;
    };
    const add = (section, button) => {
      const deck = read();
      if (st.inputError || deck.unknown.length || copiesIn(deck, c.id) >= 3) return update(deck);
      const next = L.editDeck(deck.rawParts, S.aliases, section, c.id, 1);
      if (next.length > 20000) { note.textContent = 'Deck text is too long. Your deck is unchanged.'; return; }
      rememberDeck(); st.q = next; st.editing = true; keepDeck();
      update(read(), true);
      if (button.disabled) viewDeck.focus({ preventScroll: true });
    };
    main.onclick = () => add(L.isExtra(c.type) ? 'extra' : 'main', main);
    side.onclick = () => add('side', side);
    update(read());
  }
  /** Your own deck, or with `arg` one from a shared link, which is only shown until you choose to edit a copy. */
  function check(arg) {
    const shared = arg ? L.readShare(arg) : null, byName = deckCardNames();
    // A shared link must contain a complete exportable deck before it offers
    // any copy action. Hand-crafted links can have known IDs but no Main Deck.
    if (arg && (!shared || !L.formatParsedDeck(L.parseDeck(shared.q, S.byId, S.aliases, byName), S.byId, S.aliases).text))
      return missing("This deck link doesn't work", 'check', 'Build or check a deck');
    const st = shared || S.ui.check;
    set(`<a class="btn back" href="#types">← Decks</a><h1 class="sub check-title">${shared ? 'Shared deck' : 'Build or check a deck'}</h1>
      <textarea id="deck-text" rows="4" spellcheck="false" aria-label="Your deck" placeholder="Paste a .ydk file, ydke:// link or card list">${esc(st.q)}</textarea>
      <div class="links check-links"><button class="btn" id="open">Open .ydk file</button><input type="file" id="file" accept=".ydk,.txt" hidden><button class="btn" id="example">Try an example</button><button class="btn" id="edit"></button><button class="btn" id="clear">Clear</button><button class="btn" id="undo" hidden>Undo</button><button class="btn" id="redo" hidden>Redo</button><button class="btn" id="save" hidden></button><button class="btn" id="share" hidden>Copy link</button><button class="btn" id="own-ydk" hidden>Download .ydk</button><button class="btn" id="own-print" hidden>Print list</button></div><p class="caption" id="file-note" role="status" hidden></p>
      <form id="save-form" hidden><label class="field">Deck name<input id="save-name" maxlength="40" required autocomplete="off"></label><button class="btn"></button></form>
      <details class="data-details" id="my-decks" hidden><summary></summary><div class="tiles"></div></details>
      <div id="add" hidden><div class="refine"><label class="field">Add a card<input type="search" id="add-name" placeholder="Card name or ID" maxlength="128" autocomplete="off"></label><div class="field">To<div class="seg" role="group" aria-label="Add to"><button data-to="" aria-pressed="true">Main / Extra</button><button data-to="side" aria-pressed="false">Side</button></div></div></div><p class="caption" id="add-note" role="status"></p><h2 class="sub" id="add-title" hidden>Often in similar decks</h2><div class="ygo-grid" id="add-found"></div></div><div id="out"></div>`);
    const box = $('#deck-text'), out = $('#out'), download = $('#own-ydk'), printList = $('#own-print'), edit = $('#edit'), share = $('#share'), add = $('#add'), addName = $('#add-name');
    const undo = $('#undo'), redo = $('#redo'), fileNote = $('#file-note'), save = $('#save'), saveForm = $('#save-form'), saveName = $('#save-name'), mine = $('#my-decks');
    let deck, addTo = '', revision = 0;
    const copiesOf = id => copiesIn(deck, id);
    const limitNote = (note = fileNote) => { fileNote.hidden = true; note.textContent = 'Deck text is too long. Your deck is unchanged.'; note.hidden = false; };
    const changeText = (next, note) => {
      if (next === null || next === st.q) return false;
      if (next.length > 20000) { revision++; limitNote(note); return false; }
      rememberDeck(); revision++; fileNote.hidden = true; st.q = box.value = next; keepDeck(); draw(); return true;
    };
    const change = (section, id, by, note) => changeText(L.editDeck(deck.rawParts, S.aliases, section, id, by), note);
    const allowed = id => {
      const c = S.byId.get(id), status = statusValue(c, st.fmt);
      return status != null && !/Token|Skill/.test(c.type) && (st.fmt === 'Genesys' ? !/Link|Pendulum/.test(c.type) : status > 0);
    };
    const drawFound = () => {
      const q = L.normalize(addName.value), matchName = L.cardNameMatcher(addName.value, S.byId, S.aliases), seen = popular(st.fmt).seen;
      const shares = new Map(q ? [] : L.suggestCards(deck, S.decks.filter(d => ev(d).format === st.fmt), seen, allowed).map(c => [c.id, c.share]));
      $('#add-title').hidden = !shares.size;
      const found = !q ? [...shares.keys()].map(id => S.byId.get(id)) : S.cards.filter(c => matchName(c) && !/Token|Skill/.test(c.type)).sort((a, b) => (b.norm === q) - (a.norm === q) || b.norm.startsWith(q) - a.norm.startsWith(q) || (seen.get(b.id) || 0) - (seen.get(a.id) || 0) || a.name.localeCompare(b.name)).slice(0, 8);
      $('#add-note').textContent = q && !found.length ? 'No matches.' : '';
      $('#add-found').innerHTML = found.map(c => { const n = copiesOf(c.id); return `<button class="ygo-item" data-add="${c.id}" data-card="${c.id}" data-img="${c.id}" aria-label="Add ${esc(c.name)}"${n >= 3 ? ' disabled' : ''}><span class="ygo-art"><img src="${IMG}cards_small/${c.id}.jpg" alt="" width="168" height="246" decoding="async">${badge(c, st.fmt)}${n ? `<span class="ygo-qty">${n}x</span>` : ''}</span><span class="ygo-name">${esc(c.name)}</span>${shares.has(c.id) ? `<span class="usage-label">${Math.round(shares.get(c.id) * 100)}%</span>` : ''}</button>`; }).join('');
    };
    const verdictOf = (deck, fmt) => {
      const { problems, unsure } = L.deckProblems(deck, S.byId, id => statusValue(S.byId.get(id), fmt), fmt);
      return deck.unknown.length || !problems.length && unsure.length ? 'Not sure' : problems.length ? count(problems.length, 'problem') : 'Passes checks';
    };
    const drawMine = () => {
      const decks = shared ? [] : myDecks();
      mine.hidden = !decks.length || st.editing; mine.querySelector('summary').textContent = `My decks · ${decks.length}`;
      mine.querySelector('.tiles').innerHTML = decks.map((d, i) => {
        const own = L.parseDeck(d.q, S.byId, S.aliases, byName), face = [...own.main].filter(([id]) => /Monster/.test(S.byId.get(id).type)).sort((a, b) => b[1] - a[1])[0] || [...own.main, ...own.extra][0];
        const exportable = L.formatParsedDeck(own, S.byId, S.aliases).text;
        const get = exportable ? `<button class="my-deck-download" data-download="${i}" aria-label="Download ${esc(d.name)} .ydk" title="Download .ydk"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg></button>` : '';
        return `<div class="my-deck"><button class="tile" data-mine="${i}"${art(face?.[0])}><span><b>${esc(d.name)}</b>${d.fmt} · ${verdictOf(own, d.fmt)}</span></button><button class="my-deck-x" data-drop="${i}" aria-label="Delete ${esc(d.name)}">×</button>${get}</div>`;
      }).join('');
      const kept = decks.some(d => d.name === st.name && d.q === st.q && d.fmt === st.fmt);
      save.hidden = !!shared || !!st.inputError || !st.q.trim() || !L.size(deck.main) && !L.size(deck.extra) && !L.size(deck.side);
      save.disabled = kept; save.textContent = kept ? 'Saved' : 'Save';
      if (kept || save.hidden) saveForm.hidden = true;
    };
    const refreshDraftComparison = () => {
      out.querySelector('.draft-compare')?.remove();
      const facts = out.querySelector('#check-facts');
      if (!facts || shared || st.editing || st.inputError || !L.formatParsedDeck(deck, S.byId, S.aliases).text) return;
      const panel = savedComparison(deck, st.fmt, { name: st.name, q: st.q });
      if (panel) facts.after(panel);
    };
    const nameSave = () => { saveForm.lastElementChild.textContent = myDecks().some(d => d.name === saveName.value.trim()) ? 'Replace' : 'Save deck'; };
    save.onclick = () => {
      saveForm.hidden = !saveForm.hidden; if (saveForm.hidden) return;
      const near = L.closestDecks(deck, S.decks.filter(d => ev(d).format === st.fmt), 1)[0]?.deck.archetype;
      saveName.value = st.name || L.freeName(near && near !== 'Unknown' ? near : 'My deck', myDecks()); nameSave(); saveName.focus(); saveName.select();
    };
    saveName.oninput = nameSave;
    saveForm.onsubmit = e => {
      e.preventDefault(); const name = saveName.value.trim(); if (!name) return;
      const ok = storeDecks(L.saveDeck(myDecks(), { name, q: st.q, fmt: st.fmt }));
      if (ok) { if (st.name !== name) discardRedo(); st.name = name; keepDeck(); saveForm.hidden = true; }
      fileNote.textContent = ok ? `Saved ${name} in this browser.` : "This browser couldn't save the deck."; fileNote.hidden = false;
      drawMine(); refreshDraftComparison(); if (ok) edit.focus({ preventScroll: true });
    };
    mine.onclick = e => {
      const open = e.target.closest('[data-mine]'), drop = e.target.closest('[data-drop]'), get = e.target.closest('[data-download]'); if (!open && !drop && !get) return;
      const decks = myDecks(), shownName = (open || drop || get).closest('.my-deck').querySelector('b').textContent, d = decks.find(d => d.name === shownName);
      if (!d) return drawMine();
      if (get) {
        // Re-read and validate the saved list: another tab may have changed it.
        const ydk = L.formatParsedDeck(L.parseDeck(d.q, S.byId, S.aliases, byName), S.byId, S.aliases);
        if (!ydk.text) { drawMine(); return; }
        return downloadText(ydk.text, L.ydkFilename(d.name, ''));
      }
      if (drop) {
        if (!confirm(`Delete ${d.name}?`)) return;
        storeDecks(decks.filter(x => x !== d)); drawMine(); refreshDraftComparison();
        return (mine.querySelector('[data-drop]') || (box.hidden ? edit : box)).focus({ preventScroll: true });
      }
      if (!mayReplace(d.q, d.fmt)) return;
      if (d.q !== st.q || d.fmt !== st.fmt || d.name !== st.name) { rememberDeck(); myStarters.clear(); }
      Object.assign(st, { fmt: d.fmt, name: d.name }); box.value = d.q; mine.open = false; read(d.q); scrollTo(0, 0); edit.focus({ preventScroll: true });
    };
    const draw = () => {
      deck = L.parseDeck(st.q, S.byId, S.aliases, byName); drawMine();
      const canEdit = !st.inputError && !deck.unknown.length, editing = st.editing && canEdit;
      edit.hidden = !canEdit; edit.textContent = shared ? 'Edit a copy' : editing ? 'Done editing' : st.q.trim() ? 'Edit cards' : 'Build a deck';
      add.hidden = !editing; box.hidden = editing || !!shared; if (editing) drawFound();
      share.hidden = download.hidden = printList.hidden = true; download.onclick = paper = null; undo.hidden = !!shared || !deckHistory.length; redo.hidden = !!shared || !deckFuture.length; $('#open').hidden = !!shared;
      $('#clear').hidden = !!shared || !st.q && !st.inputError; $('#example').hidden = !!st.q.trim() || !!st.inputError || editing;
      if (st.inputError) { out.innerHTML = '<p class="check-unread" role="status">Deck text is too long.</p>'; return; }
      if (!st.q.trim()) { out.innerHTML = ''; return; }
      const parts = [['Main Deck', deck.main, 'main'], ['Extra Deck', deck.extra, 'extra'], ['Side Deck', deck.side, 'side']].filter(p => p[1].size);
      const ydk = L.formatParsedDeck(deck, S.byId, S.aliases);
      if (ydk.text) {
        share.hidden = download.hidden = printList.hidden = false;
        paper = { deck, own: true, get title() { return !shared && st.name || 'Deck list'; } }; // the name can change on Save
        download.onclick = () => downloadText(ydk.text, !shared && st.name ? L.ydkFilename(st.name, '') : 'deck-my-list.ydk');
      }
      const unread = deck.unknown.length ? `<p class="check-unread" role="status"><b>Not recognized:</b> ${esc(deck.unknown.slice(0, 8).join(', '))}${deck.unknown.length > 8 ? ` and ${deck.unknown.length - 8} more` : ''}</p>` : '';
      if (!parts.length) { out.innerHTML = unread; return; }
      const results = new Map(FORMATS.map(f => [f, L.deckProblems(deck, S.byId, id => statusValue(S.byId.get(id), f), f)]));
      const state = f => deck.unknown.length ? 'unsure' : results.get(f).problems.length ? 'bad' : results.get(f).unsure.length ? 'unsure' : 'good';
      const verdict = f => { const { problems: p, points } = results.get(f); return state(f) === 'unsure' ? 'Not sure' : p.length ? count(p.length, 'problem') : f === 'Genesys' ? `Passes · ${points} pts` : 'Passes checks'; };
      const { problems, unsure } = results.get(st.fmt);
      const canFix = p => !shared && canEdit && (p.to || p.max != null), fixWords = p => p.to ? `Move ${nameOf(p.id)} to the ${p.to === 'main' ? 'Main' : 'Extra'} Deck` : `Remove ${copiesOf(p.id) - p.max} ${nameOf(p.id)}`;
      const effective = S.formatLists?.formats?.[st.fmt]?.effective;
      let total = 0, unpriced = 0; for (const [, m] of parts) for (const [id, n] of m) { const p = S.byId.get(id).price; if (p != null) total += p * n; else unpriced += n; }
      const near = deck.unknown.length || editing ? [] : L.closestDecks(deck, S.decks.filter(d => ev(d).format === st.fmt));
      out.innerHTML = unread + (!ydk.text && !deck.unknown.length && !editing ? '<p class="caption">Download unavailable: ' + esc(ydk.reason) + '.</p>' : '') + `<div class="verdicts" role="group" aria-label="Format">${FORMATS.map(f => `<button data-fmt="${f}" aria-pressed="${f === st.fmt}"><b>${f}</b><span class="${state(f)}">${verdict(f)}</span></button>`).join('')}</div>
        ${problems.length || unsure.length ? `<ul class="check-problems">${[...problems, ...unsure.map(id => ({ id, text: `no ${st.fmt} status in the saved card data` }))].map(p => `<li><span>${p.id ? `<a href="#card/${p.id}" data-card="${p.id}" data-img="${p.id}">${esc(nameOf(p.id))}</a>: ` : ''}${esc(p.text)}</span>${canFix(p) ? `<button class="btn" data-fix="${problems.indexOf(p)}" aria-label="${esc(fixWords(p))}">${p.to ? 'Move' : 'Remove'}${p.max ? ` ${copiesOf(p.id) - p.max}` : ''}</button>` : ''}</li>`).join('')}</ul>` : ''}
        <p class="caption" id="check-facts">${effective ? `${st.fmt} list from ${date(effective)} · ` : ''}${total ? `About ${money(total)}${unpriced || deck.unknown.length ? ' (partial)' : ''}` : 'No price'}</p>
        ${near.length ? `<h2 class="sub">Closest tournament decks</h2><div class="tiles" id="near">${near.map(({ deck: d, share }) => `<a class="tile" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${esc(d.archetype === 'Unknown' ? d.player || 'Unknown player' : d.archetype)}</b>${Math.round(share * 100)}% the same<br>${esc(ev(d).name)} · ${date(ev(d).date)}</span></a>`).join('')}</div>` : ''}
        ${parts.map(([label, m, key]) => `<section class="deck-section"><h3 class="section-heading">${label} · ${count(L.size(m), 'card')}</h3>${key === 'main' ? mixBar(m) : ''}${editing ? editGrid(m, st.fmt, deck.images, key, copiesOf) : deckGrid(m, st.fmt, deck.images)}</section>`).join('')}`;
      if (near.length) $('#near').after(diffPanel(deck, near, st.fmt));
      if (!deck.unknown.length && !editing) $('#check-facts').after(handPanel(deck.main, st.fmt, deck.images, shared ? undefined : myStarters, shared ? undefined : discardRedo));
      refreshDraftComparison();
      out.querySelectorAll('[data-fix]').forEach((b, at) => b.onclick = () => {
        const p = problems[+b.dataset.fix], done = fixWords(p).replace('Move', 'Moved').replace('Remove', 'Removed'); hidePeek();
        if (!changeText(L.fixProblem(deck.rawParts, S.aliases, p))) return;
        fileNote.textContent = done + '.'; fileNote.hidden = false;
        const left = out.querySelectorAll('[data-fix]'); (left[Math.min(at, left.length - 1)] || undo).focus({ preventScroll: true });
      });
      out.querySelectorAll('[data-fmt]').forEach(b => b.onclick = () => { if (!shared && st.fmt !== b.dataset.fmt) discardRedo(); st.fmt = b.dataset.fmt; if (!shared) keepDeck(); draw(); $(`[data-fmt="${st.fmt}"]`).focus({ preventScroll: true }); });
    };
    const read = text => {
      revision++;
      // Reject oversized input before changing the current draft or browser storage.
      if (text.length > 20000) { box.value = st.q; limitNote(); return; }
      fileNote.hidden = true; st.inputError = false; st.q = text; keepDeck(); draw();
    };
    const load = text => {
      if (text.length > 20000) { read(text); return; }
      if (text !== st.q) { rememberDeck(); myStarters.clear(); st.name = ''; }
      box.value = text; read(text);
    };
    printList.onclick = () => print();
    const restore = (from, to, control, other) => {
      if (shared) return;
      const previous = from.pop(); if (!previous) return;
      rememberDraft(to); revision++; fileNote.hidden = true;
      const { starters, ...draft } = previous; myStarters.clear(); starters.forEach(id => myStarters.add(id));
      Object.assign(st, draft); box.value = st.q; keepDeck(); hidePeek(); draw();
      (!control.hidden ? control : !other.hidden ? other : box.hidden ? addName : box).focus({ preventScroll: true });
    };
    undo.onclick = () => restore(deckHistory, deckFuture, undo, redo);
    redo.onclick = () => restore(deckFuture, deckHistory, redo, undo);
    share.onclick = async () => {
      const url = `${location.href.split('#')[0]}#check/${st.fmt}/${L.shareCode(deck.rawParts)}`;
      try { await navigator.clipboard.writeText(url); share.textContent = 'Copied'; } catch (_) { share.textContent = 'Copy failed'; }
      setTimeout(() => { share.textContent = 'Copy link'; }, 2000);
    };
    edit.onclick = () => { if (shared) return editCopy(L.formatParsedDeck(deck, S.byId, S.aliases).text, st.fmt); st.editing = !st.editing; draw(); if (st.editing) addName.focus(); };
    addName.oninput = drawFound;
    add.querySelectorAll('[data-to]').forEach(b => b.onclick = () => { addTo = b.dataset.to; add.querySelectorAll('[data-to]').forEach(x => x.setAttribute('aria-pressed', x === b)); });
    $('#add-found').onclick = e => {
      const b = e.target.closest('[data-add]'); if (!b) return;
      const id = +b.dataset.add, at = [...view.querySelectorAll('[data-add]')].indexOf(b); hidePeek();
      if (!change(addTo || (L.isExtra(S.byId.get(id).type) ? 'extra' : 'main'), id, 1, $('#add-note'))) return;
      $('#add-note').textContent = `Added ${nameOf(id)}. ${copiesOf(id)} of 3 in the deck.`;
      // A suggestion leaves the list once it's in the deck, so move to the one that took its place.
      const all = [...view.querySelectorAll('[data-add]')], again = $(`[data-add="${id}"]`) || all[Math.min(at, all.length - 1)];
      (!again || again.disabled ? addName : again).focus({ preventScroll: true });
    };
    out.addEventListener('click', e => {
      const move = e.target.closest('[data-move]');
      if (move) {
        const [section, id] = move.dataset.move.split('-'), target = moveTarget(section, +id);
        const top = move.getBoundingClientRect().top, before = [...out.querySelectorAll(`[data-move^="${section}-"]`)], at = before.indexOf(move);
        hidePeek();
        if (!changeText(L.moveDeck(deck.rawParts, S.aliases, section, target, +id))) return;
        const same = $(`[data-move="${move.dataset.move}"]`), remaining = [...out.querySelectorAll(`[data-move^="${section}-"]`)];
        const next = same || remaining[Math.min(at, remaining.length - 1)] || $(`[data-move="${target}-${id}"]`) || addName;
        next.focus({ preventScroll: !!same });
        if (same) scrollBy(0, same.getBoundingClientRect().top - top);
        return;
      }
      const b = e.target.closest('[data-edit]'); if (!b) return;
      const [section, id, way] = b.dataset.edit.split('-'), top = b.getBoundingClientRect().top;
      const all = [...out.querySelectorAll('[data-edit]')], at = all.indexOf(b); hidePeek();
      if (!change(section, +id, way === 'more' ? 1 : -1)) return;
      // Stay on the same card, or the next one when its last copy goes, without the page jumping.
      const now = $(`[data-edit="${b.dataset.edit}"]`), left = [...out.querySelectorAll('[data-edit]')];
      const next = now && !now.disabled ? now : now ? $(`[data-edit="${section}-${id}-less"]`) : left[Math.min(at, left.length - 2)];
      if (!next) return addName.focus();
      next.focus({ preventScroll: true }); if (now) scrollBy(0, next.getBoundingClientRect().top - top);
    });
    // Textarea typing uses the browser's native undo; never restore an older deck over it.
    box.oninput = () => { if (box.value.length <= 20000) { deckHistory.length = 0; discardRedo(); if (!box.value.trim()) myStarters.clear(); } read(box.value); };
    $('#open').onclick = () => $('#file').click();
    $('#file').onchange = async e => {
      const f = e.target.files[0]; e.target.value = ''; if (!f) return;
      const request = ++revision, current = () => box.isConnected && request === revision;
      const note = message => { if (current()) { fileNote.textContent = message; fileNote.hidden = false; } };
      if (f.size > 80000) return note('File is too large. Your deck is unchanged.');
      try {
        const text = await f.text();
        if (!current()) return;
        if (text.length > 20000) return note('File is too large. Your deck is unchanged.');
        load(text);
      } catch (_) { note('File could not be read. Your deck is unchanged.'); }
    };
    $('#example').onclick = () => { const d = S.decks.filter(d => ev(d).format === 'TCG' && rank(d.placement) === 1 && L.size(d.main) >= 40).sort((a, b) => ev(b).date.localeCompare(ev(a).date) || b.id - a.id).find(d => L.formatYdk(d.rawParts, S.byId, S.aliases).text); if (d) load(L.formatYdk(d.rawParts, S.byId, S.aliases).text); };
    $('#clear').onclick = () => { load(''); (undo.hidden ? (st.editing ? addName : box) : undo).focus(); };
    mine.open = !st.q.trim(); draw();
  }

  /* ---- decks you can build from the cards you own: kept in this browser, never sent anywhere ---- */
  const OWNED_KEY = 'decklab-owned', OWNED_LIMIT = 200000;
  let ownedText = null, ownedCards = null, ownedUnknown = 0; // read when first needed
  const ownedList = () => { if (ownedText === null) try { ownedText = localStorage.getItem(OWNED_KEY) || ''; } catch (_) { ownedText = ''; } return ownedText; };
  const readOwned = text => L.parseDeck(text, S.byId, S.aliases, deckCardNames(), OWNED_LIMIT);
  const owned = () => {
    if (!ownedCards) { const list = readOwned(ownedList()); ownedCards = L.copiesOwned(list); ownedUnknown = list.unknown.length; }
    return ownedCards;
  };
  const cost = cards => { let sum = 0, partial = false; for (const [id, n] of cards) { const p = S.byId.get(id)?.price; if (p != null) sum += p * n; else partial = true; } return sum ? ` · about ${money(sum)}${partial ? ' (partial)' : ''}` : ''; };
  /** On a tournament deck: the cards you'd still need. Nothing until you've listed cards that are in it. */
  function needPanel(d, fmt, verified) {
    const panel = document.createElement('details'), need = L.neededCards(owned(), d), left = L.size(need);
    if (left === L.size(d.main) + L.size(d.extra)) { panel.hidden = true; return panel; }
    panel.className = 'data-details'; panel.id = 'need';
    const text = verified ? L.missingCardText(need, S.byId) : null;
    panel.innerHTML = left ? `<summary>You need ${count(left, 'more card')}${cost(need)}</summary>${text ? '<div class="links"><button class="btn" id="missing-text">Download missing cards</button></div>' : ''}${deckGrid(need, fmt, d.images)}<p class="caption">Main and Extra Deck only.${ownedUnknown ? ' Unrecognized owned cards not counted.' : ''}${verified ? '' : ' Incomplete tournament list.'}</p>` : verified ? '<summary>You own this Main and Extra Deck</summary><a class="btn" href="#owned">My cards</a>' : '<summary>You own the recorded cards</summary><p class="caption">Incomplete tournament list.</p>';
    if (text) panel.querySelector('#missing-text').onclick = () => downloadText(text, L.ydkFilename(d.archetype, d.player, d.id).replace(/^deck-/, 'missing-').replace(/\.ydk$/, '.txt'), 'text/plain;charset=utf-8');
    return panel;
  }
  function ownedDecks() {
    const st = S.ui.owned, saved = myDecks(), budgetLevels = [0, 5, 10, 25, 50, 100, 200], since = new Date(new Date(S.latest + 'T12:00:00Z') - 183 * 864e5).toISOString().slice(0, 10);
    set(`<a class="btn back" href="#types">← Decks</a><h1 class="sub check-title">Decks I can build</h1>
      <textarea id="owned-text" rows="6" spellcheck="false" aria-label="My cards" aria-describedby="owned-note" placeholder="Paste the cards you own&#10;3 Ash Blossom &amp; Joyous Spring&#10;1 Raigeki">${esc(ownedList())}</textarea>
      <div class="links check-links"><button class="btn" id="owned-open">Add .ydk files</button><input type="file" id="owned-files" accept=".ydk,.txt" multiple hidden>${saved.length ? '<button class="btn" id="owned-saved">Add my saved decks</button>' : ''}<button class="btn" id="owned-clear">Clear</button></div>
      <p class="caption" id="owned-note" role="status"></p><p class="check-unread" id="owned-unread" hidden></p>
      <div class="filters owned-filters"><div class="field">Format<div class="seg" role="group" aria-label="Format">${FORMATS.map(f => `<button data-fmt="${f}" aria-pressed="${f === st.fmt}">${f}</button>`).join('')}</div></div><label class="field">Sort by<select id="owned-sort"><option value="">Fewest missing cards</option><option value="price"${st.sort === 'price' ? ' selected' : ''}>Lowest missing price</option></select></label><label class="field">Max missing cost (USD)<select id="owned-budget"><option value="">Any</option>${budgetLevels.map(n => `<option value="${n}"${st.budget === String(n) ? ' selected' : ''}>$${n}</option>`).join('')}</select></label></div><div id="out"></div>`);
    const box = $('#owned-text'), out = $('#out'), note = $('#owned-note'), unread = $('#owned-unread');
    const draw = () => {
      const have = owned(), any = have.size > 0;
      view.querySelector('.filters').hidden = !any; $('#owned-clear').hidden = !box.value;
      const budget = st.budget === '' ? null : +st.budget;
      const found = any ? L.buildableDecks(have, S.decks.filter(d => ev(d).format === st.fmt && ev(d).date >= since), .25, S.byId, st.sort, budget) : [];
      st.page = Math.min(st.page, Math.max(0, Math.ceil(found.length / 12) - 1));
      out.innerHTML = !any ? '' : found.length ? `<div class="tiles">${found.slice(st.page * 12, st.page * 12 + 12).map(({ deck: d, left, price }) => `<a class="tile" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${esc(d.archetype === 'Unknown' ? d.player || 'Unknown player' : d.archetype)}</b>${left ? `Need ${count(left, 'card')} · ${price == null ? 'No full estimate' : 'about ' + money(price)}` : '<i class="won">You own it all</i>'}<br>${esc(ev(d).name)}</span></a>`).join('')}</div>${pager(st, found.length, 12)}<p class="caption">Main and Extra Deck · Since ${date(since)} · Catalog estimates (USD)</p>` : budget != null ? '<p class="caption">No decks with a full missing-card estimate within budget.</p>' : '<p class="caption">No recent tournament deck shares a quarter of its cards with yours yet. Add more cards.</p>';
      step(out, st, draw);
    };
    const read = text => {
      if (text.length > OWNED_LIMIT) { note.textContent = 'That list is too long. Your cards are unchanged.'; box.value = ownedList(); return; }
      const list = readOwned(text), n = L.size(L.copiesOwned(list));
      ownedText = text; ownedCards = L.copiesOwned(list); ownedUnknown = list.unknown.length; st.page = 0;
      let kept = true; try { localStorage.setItem(OWNED_KEY, text); } catch (_) { kept = false; }
      note.textContent = !text.trim() ? '' : count(n, 'card') + (kept ? ' saved in this browser' : ". This browser couldn't save them.");
      unread.hidden = !list.unknown.length;
      unread.innerHTML = list.unknown.length ? `<b>Not recognized:</b> ${esc(list.unknown.slice(0, 8).join(', '))}${list.unknown.length > 8 ? ` and ${list.unknown.length - 8} more` : ''}` : '';
      draw();
    };
    /** Add whole decks. What couldn't be read stays in the box, so nothing you typed is lost. */
    const addLists = texts => {
      const now = readOwned(box.value); let all = L.copiesOwned(now); const lost = [...now.unknown];
      for (const text of texts) { const list = readOwned(text); all = L.mergeOwned(all, L.copiesOwned(list)); lost.push(...list.unknown); }
      box.value = [...lost, ...[...all].map(([id, n]) => [n, nameOf(id)]).sort((a, b) => a[1].localeCompare(b[1], 'en')).map(([n, name]) => `${n} ${name}`)].join('\n'); read(box.value);
    };
    let typing; box.oninput = () => { clearTimeout(typing); typing = setTimeout(() => { if (box.isConnected) read(box.value); }, 250); };
    box.onchange = () => { clearTimeout(typing); if (box.value !== ownedText) read(box.value); }; // redrawing here would swallow a tap on a deck
    $('#owned-open').onclick = () => $('#owned-files').click();
    $('#owned-files').onchange = async e => {
      const files = [...e.target.files]; e.target.value = '';
      if (files.some(f => f.size > 80000)) { note.textContent = 'A file is too large. Your cards are unchanged.'; return; }
      try { const texts = await Promise.all(files.map(f => f.text())); if (box.isConnected) addLists(texts); } catch (_) { note.textContent = 'A file could not be read. Your cards are unchanged.'; }
    };
    if (saved.length) $('#owned-saved').onclick = () => addLists(saved.map(d => d.q));
    $('#owned-clear').onclick = () => { if (!confirm('Clear your cards?')) return; clearTimeout(typing); box.value = ''; read(''); box.focus(); };
    view.querySelectorAll('[data-fmt]').forEach(b => b.onclick = () => { st.fmt = b.dataset.fmt; st.page = 0; view.querySelectorAll('[data-fmt]').forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); });
    $('#owned-sort').onchange = e => { st.sort = e.target.value; st.page = 0; draw(); };
    $('#owned-budget').onchange = e => { st.budget = e.target.value; st.page = 0; draw(); };
    const page = st.page; if (ownedList()) { read(ownedList()); st.page = page; } draw();
  }

  /* ---- tournaments ---- */
  function eventTile(i, ds, matched = ds.length, query = '') {
    const e = S.events[i], best = ds.reduce((m, d) => rank(d.placement) < rank(m.placement) ? d : m);
    return `<a class="tile" href="#event/${i}"${query ? ` data-event-query="${esc(query)}"` : ''}${art(best.tileArt || ds.find(d => d.tileArt)?.tileArt)}><span><b>${esc(e.name)}</b>${e.format === 'TCG' ? '' : e.format + ' · '}${date(e.date)} · ${matched < ds.length ? `${matched} of ${count(ds.length, 'deck')}` : count(ds.length, 'deck')}${rank(best.placement) === 1 ? `<i class="won">Won by ${esc(best.archetype === 'Unknown' ? best.player || 'unknown player' : best.archetype)}</i>` : ''}</span></a>`;
  }

  function matchingEvents(ds, query) {
    const matches = L.deckSearchMatcher(query, S.byId, S.aliases);
    return byEvent(ds).map(([i, all]) => [i, all, all.filter(matches).length]).filter(([, , n]) => n)
      .sort((a, b) => S.events[b[0]].date.localeCompare(S.events[a[0]].date) || b[2] - a[2] || S.events[a[0]].name.localeCompare(S.events[b[0]].name));
  }

  function events() {
    const st = S.ui.events; set(filters(st, 'Search events', 'Player, deck, event or card', true));
    bind(st, function draw() {
      const q = L.normalize(st.q), out = $('#out'), ds = S.decks.filter(d => st.fmt === 'All' || ev(d).format === st.fmt);
      const list = matchingEvents(ds, st.q);
      st.page = Math.min(st.page, Math.max(0, Math.ceil(list.length / 24) - 1));
      out.innerHTML = (q ? `<p class="caption" style="margin-bottom:14px">${count(list.length, 'tournament')}</p>` : '') + (list.length ? `<div class="tiles">${list.slice(st.page * 24, st.page * 24 + 24).map(([i, all, n]) => eventTile(i, all, n, q ? st.q : '')).join('')}</div>` + pager(st, list.length, 24) : '<p class="caption">No tournaments match your filters.</p>'); step(out, st, draw);
    });
  }
  const eventQueries = new Map();
  // Carry only the query of a deliberately opened matching event, not other events' searches.
  view.addEventListener('click', e => {
    const a = e.target.closest?.('a[data-event-query]');
    if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0)
      eventQueries.set(+a.hash.slice('#event/'.length), a.dataset.eventQuery);
  });
  function eventPage(i) {
    const e = S.events[+i]; if (!e) return missing('Tournament not found', 'events', 'Tournaments');
    const ds = S.decks.filter(d => d.event === +i).sort((a, b) => rank(a.placement) - rank(b.placement) || (a.player || '').localeCompare(b.player || '')), groups = new Map();
    for (const d of ds) { const n = [4, 8, 16, 32, 64, 128].find(n => rank(d.placement) <= n), k = n ? `Top ${n}` : 'Other results'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(d); }
    const place = p => rank(p) === 1 ? 'Winner' : rank(p) === 2 ? 'Runner-Up' : /^(\d+(st|nd|rd|th) place)$/i.test(p) ? p : '';
    const row = d => `<a class="tile row" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${place(d.placement) ? place(d.placement) + ' · ' : ''}${esc(d.player || 'Unknown player')}</b>${esc(d.archetype)}</span></a>`;
    set(`<a class="btn back" href="#events">← Events</a><div class="event-heading"><h2>${esc(e.name)}</h2><div>${date(e.date)} · ${e.format}</div>${ds.length > 1 ? `<p class="spread" aria-label="Deck types here">${grouped(ds).map(g => `<a href="${typeHref(g[0].archetype, e.format)}">${esc(g[0].archetype)}${g.length > 1 ? ` <b>${g.length}</b>` : ''}</a>`).join('')}</p>` : ''}</div>${ds.length > 1 ? `<label class="field event-find"><input type="search" id="event-find" aria-label="Find a player, deck or card" placeholder="Player, deck or card" value="${esc(eventQueries.get(+i) || '')}" maxlength="128" autocomplete="off"></label><p class="caption" id="event-matches" role="status"></p>` : ''}<div id="event-results"></div>`);
    const box = $('#event-find');
    const draw = () => {
      const q = L.normalize(box?.value || ''), matches = L.deckSearchMatcher(box?.value || '', S.byId, S.aliases); let matched = 0;
      $('#event-results').innerHTML = [...groups].map(([k, g]) => {
        const results = g.filter(matches);
        matched += results.length;
        return results.length ? `<h3 class="tournament-placement-group">${k}</h3>${results.map(row).join('')}` : '';
      }).join('');
      if (box) $('#event-matches').textContent = q ? matched ? `${matched} of ${ds.length} decks` : 'No matching decks.' : '';
    };
    if (box) box.oninput = () => { if (box.value) eventQueries.set(+i, box.value); else eventQueries.delete(+i); draw(); };
    draw();
  }

  /* ---- home and market ---- */
  const newsTiles = list => `<div class="news-grid">${list.map(([title, url, summary, image, day]) => `<a class="news-tile" href="${esc(url)}" target="_blank" rel="noopener"><div class="news-art">${image ? `<img src="${esc(image)}" alt="" loading="lazy" decoding="async">` : ''}</div><div class="news-copy"><span class="news-meta">YGOrganization${day ? ' · ' + date(day) : ''}</span><h3>${esc(title)}</h3><p>${esc(summary)}</p><span class="news-read">Read ↗</span></div></a>`).join('')}</div>`;
  const heading = (title, route, more, q) => `<div class="home-head"><h2>${title}</h2><a href="#${route}"${q == null ? '' : ` data-find="${esc(q)}"`}>${more} →</a></div>`;
  const byEvent = ds => { const m = new Map(); for (const d of ds) { if (!m.has(d.event)) m.set(d.event, []); m.get(d.event).push(d); } return [...m].sort((a, b) => S.events[b[0]].date.localeCompare(S.events[a[0]].date) || b[1].length - a[1].length || S.events[b[0]].name.localeCompare(S.events[a[0]].name)); };
  function findAll(text) {
    const q = L.normalize(text), matchName = L.cardNameMatcher(text, S.byId, S.aliases), seen = popular('TCG').seen;
    const cs = S.cards.filter(matchName).sort((a, b) => (b.norm === q) - (a.norm === q) || (seen.get(b.id) || 0) - (seen.get(a.id) || 0) || a.name.localeCompare(b.name));
    const ts = grouped(S.decks.filter(d => L.normalize(d.archetype).includes(q))), es = matchingEvents(S.decks, text);
    return (cs.length ? heading('Cards', 'cards', 'All matches', text) + `<div class="ygo-grid">${cs.slice(0, 8).map(c => item(c.id, 'TCG', '')).join('')}</div>` : '')
      + (ts.length ? `<div class="home-head"><h2>Deck types</h2></div>${typeTiles(ts.slice(0, 4))}` : '')
      + (es.length ? heading('Tournaments', 'events', `See ${count(es.length, 'tournament')}`, text) + `<div class="tiles">${es.slice(0, 4).map(([i, ds, n]) => eventTile(i, ds, n, text)).join('')}</div>` : '')
      || '<p class="caption">No matches. Try another search.</p>';
  }
  function news() {
    set(`<section class="home-find"><h1>Find cards &amp; decks</h1><input type="search" id="find" aria-label="Search cards by name or ID, decks, players and tournaments" placeholder="Card, ID, deck, player, event" value="${esc(S.ui.find || '')}" maxlength="128" autocomplete="off"><a class="btn check-link" href="#check">Build or check a deck</a></section><div id="out"></div>`);
    const since = new Date(new Date(S.latest + 'T12:00:00Z') - 30 * 864e5).toISOString().slice(0, 10), tcg = S.decks.filter(d => ev(d).format === 'TCG');
    const overview = followedTiles() + heading('Latest tournaments', 'events', 'All tournaments') + `<div class="tiles">${byEvent(tcg).slice(0, 4).map(([i, ds]) => eventTile(i, ds)).join('')}</div>`
      + heading('Top decks this month', 'types', 'All deck types') + typeTiles(grouped(tcg.filter(d => ev(d).date >= since)).slice(0, 4))
      + '<div class="home-head"><h2>Card news</h2></div><div id="news"><p class="caption">Loading news…</p></div>';
    const fill = () => { const box = $('#news'); if (box) box.innerHTML = newsTiles(S.home.news); };
    const draw = () => {
      if (L.normalize(S.ui.find)) { $('#out').innerHTML = findAll(S.ui.find); return; }
      $('#out').innerHTML = overview;
      if (S.home) fill(); else home().then(h => { S.home = h; fill(); }).catch(() => { const box = $('#news'); if (box) box.innerHTML = '<p class="caption">News could not be loaded. Reload the page to try again.</p>'; });
    };
    $('#find').oninput = e => { S.ui.find = e.target.value; draw(); };
    // "See all" carries the search over to the full page.
    $('#out').onclick = e => { const a = e.target.closest('[data-find]'); if (!a) return; const st = S.ui[a.hash.slice(1)]; st.q = a.dataset.find; st.page = 0; if (a.hash === '#cards') { st.searchIn = 'Name'; st.attribute = st.race = st.scale = ''; st.monsterFiltersOpen = false; st.pointsCap = st.limit = ''; } delete st.kind; delete st.sort; if (st.fmt !== 'TCG' || a.hash === '#events') st.fmt = a.hash === '#events' ? 'All' : 'TCG'; };
    draw();
  }
  // Preserve parenthesized names when they are real catalog names; otherwise resolve the printing suffix.
  function marketProduct(full, byName) {
    const print = byName.has(L.normalize(full)) ? '' : full.match(/\s*\(([^)]*)\)\s*$/)?.[1] || '';
    const name = print ? full.replace(/\s*\([^)]*\)\s*$/, '') : full;
    return { print, name, id: byName.get(L.normalize(name)) };
  }
  async function market() {
    const here = location.hash; if (!S.home) set('<p class="caption">Loading rankings…</p>');
    try { const [{ market: m }] = await Promise.all([S.home || home(), currentPrices()]); if (here !== location.hash) return;
      const byName = new Map(S.cards.map(c => [c.norm, c.id]));
      if (!m.bands[S.ui.band]) S.ui.band = 0;
      set(`<h2 class="sub" style="margin-top:6px">Best sellers</h2><p class="caption market-snapshot">${esc(priceSnapshot().note)} · USD</p><p class="caption historical-caption">Ranked by copies sold · ${esc(m.period)}</p><label class="field market-search">Search rankings<input id="market-search" type="search" placeholder="Card, set or rarity" value="${esc(S.ui.marketQuery)}" maxlength="128"></label><div class="bands" role="group" aria-label="Historical average sale price range"><span class="caption band-label">Report avg.</span>${m.bands.map((b, i) => `<button class="btn" data-band="${i}">${esc(b.label)}</button>`).join('')}</div><div id="out"></div>`);
      const sale = ([r, full, setName, price], i) => {
        const { print, name, id } = marketProduct(full, byName), top = i < 3, quoted = marketRows(full, setName);
        const identities = [...new Set(quoted.map(r => [r.number, priceNorm(print) === priceNorm(r.rarity) ? null : r.rarity, r.edition].filter(Boolean).join(' · ')))];
        const body = `<span class="sale-rank">${r}</span><span class="sale-pic">${id ? `<img src="${IMG}cards_small/${id}.jpg" alt="" width="168" height="246"${top ? '' : ' loading="lazy"'} decoding="async">` : ''}</span><span class="sale-copy"><b>${esc(name)}</b>${print ? `<em>${esc(print)}</em>` : ''}<span>${esc(setName)}</span>${identities.map(label => `<small>${esc(label)}</small>`).join('')}${!id ? '<small>Card detail unavailable</small>' : ''}</span><span class="sale-price">${marketValues(quoted)}<small class="historical-price">Report avg. ${esc(saleMoney(price))}</small></span>`;
        return `<li${top ? ' class="top"' : ''}>${id ? `<a class="sale" href="#card/${id}" data-card="${id}" data-img="${id}" data-sale-price="${Number.isFinite(price) ? price : ''}" data-sale-product="${esc(full)}" data-sale-set="${esc(setName)}" data-sale-period="${esc(m.period)}"${top ? art(id) : ''}>${body}</a>` : `<div class="sale">${body}</div>`}</li>`;
      };
      const draw = () => {
        hidePeek();
        const b = m.bands[S.ui.band], words = L.normalize(S.ui.marketQuery).split(' ').filter(Boolean), searching = words.length > 0;
        $('.bands').hidden = searching;
        view.querySelectorAll('[data-band]').forEach(x => x.setAttribute('aria-pressed', +x.dataset.band === S.ui.band));
        const match = ([, full, setName]) => {
          const quoted = marketRows(full, setName);
          const text = L.normalize([full, setName, ...quoted.flatMap(r => [r.number, r.rarity, r.edition])].join(' '));
          return words.every(word => text.includes(word));
        };
        // Search across the complete report, but keep each original rank and price band.
        const groups = searching ? m.bands.map(band => [band, band.cards.filter(match)]).filter(([, rows]) => rows.length) : [[b, b.cards]];
        const results = groups.map(([band, rows]) => (searching ? `<h3 class="section-heading market-band-heading">Report avg. ${esc(band.label)}</h3>` : '') + `<ol class="sales">${rows.map(row => sale(row, band.cards.indexOf(row))).join('')}</ol>`).join('');
        $('#out').innerHTML = (results || '<p class="caption" role="status">No matching ranked products.</p>') + `<details class="data-details"><summary>About rankings &amp; prices</summary><p class="caption">TCGplayer via TCGCSV matches exact sets, printings and editions in a daily snapshot. Unavailable prices never fall back to report averages. Bands use historical average sales for ${esc(m.period)}, not market prices. Card pages have links to live product prices and separate YGOPRODeck catalog estimates. Images may show standard printings.</p><div class="links">${m.report ? `<a class="btn" href="${esc(m.report)}" target="_blank" rel="noopener">TCGplayer report ↗</a>` : ''}${!searching && b.csv ? `<a class="btn" href="${esc(b.csv)}">Download report</a>` : ''}</div></details>`;
      };
      $('#market-search').oninput = e => { S.ui.marketQuery = e.target.value; draw(); };
      view.querySelectorAll('[data-band]').forEach(x => x.onclick = () => { S.ui.band = +x.dataset.band; draw(); }); draw();
    } catch (_) { set('<p class="caption">Rankings could not be loaded. Reload the page to try again.</p>'); }
  }
  function missing(title, route, label) { set(`<h2 class="sub">${title}</h2><a class="btn" href="#${route}">Go to ${label}</a>`); }

  /* ---- routing: Back returns to the same filters, page and scroll position ---- */
  const routes = { home: news, cards, card, types, type, deck, events, event: eventPage, market, banlist, check, owned: ownedDecks }, parent = { check: 'types', owned: 'types', card: 'cards', type: 'types', deck: 'events', event: 'events' };
  const scrolls = new Map(); let current = null;
  const titles = { cards: 'Card Search', types: 'Deck Types', events: 'Tournaments', market: 'Market', banlist: 'Ban & point lists', check: 'Build or check a deck', owned: 'Decks I can build' };
  try { const saved = JSON.parse(sessionStorage.getItem('decklab-ui') || '{}'); for (const k in S.ui) if (typeof saved[k] === typeof S.ui[k]) S.ui[k] = typeof saved[k] === 'object' ? { ...S.ui[k], ...saved[k] } : saved[k]; } catch (_) {}
  try {
    if (!S.ui.check.q) {
      const q = localStorage.getItem(DECK_KEY) || '';
      S.ui.check.q = q;
      const meta = JSON.parse(localStorage.getItem(DRAFT_META) || 'null');
      if (meta?.q === q && FORMATS.includes(meta.fmt)) {
        S.ui.check.fmt = meta.fmt;
        S.ui.check.name = typeof meta.name === 'string' && meta.name.length <= 40 ? meta.name : '';
      }
    }
  } catch (_) {}
  addEventListener('pagehide', () => { try { sessionStorage.setItem('decklab-ui', JSON.stringify(S.ui)); } catch (_) {} });
  history.scrollRestoration = 'manual';
  addEventListener('scroll', () => { if (current != null) scrolls.set(current, scrollY); }, { passive: true });
  let clicked = false, clickedScroll = 0; document.addEventListener('click', e => { const a = e.target.closest?.('a[href^="#"]'); clicked = !!a && !a.matches('.back'); if (clicked) clickedScroll = scrollY; });
  let restoreController = null;
  function route(moved) {
    restoreController?.abort(); restoreController = null;
    hidePeek(); const [r, ...rest] = location.hash.slice(1).split('/'), name = Object.hasOwn(routes, r) ? r : 'home';
    document.querySelectorAll('nav a').forEach(a => { if (a.hash === '#' + (parent[name] || name)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    let arg = rest.join('/'); try { arg = decodeURIComponent(arg); } catch (_) {}
    // The touch browser may scroll again while following a link. Remember the
    // point where it was activated, not a later scroll event from the navigation.
    if (clicked && current !== null && current !== location.hash) scrolls.set(current, clickedScroll);
    if ((name === 'card' || name === 'deck') && clicked && current !== null && current !== location.hash) {
      const key = name === 'card' ? 'decklabCardReturn' : 'decklabDeckReturn';
      history.replaceState({ ...history.state, [key]: current || '#home' }, '');
    }
    current = paper = null; view.dataset.route = name; const rendered = routes[name](arg);
    const heading = (name === 'check' && arg ? '' : titles[name]) || (name !== 'home' && $('h1,h2')?.textContent); document.title = (heading ? heading + ' · ' : '') + 'Yu-Gi-Oh! Deck Lab';
    const hash = location.hash, offset = clicked ? 0 : scrolls.get(hash) || 0;
    if (moved) {
      view.focus({ preventScroll: true }); scrollTo(0, offset);
      // Text and price sections can change a card page's height after the
      // first scroll (especially on phones). Restore again after they settle,
      // unless the person has already interacted or gone somewhere else.
      if (name === 'card' && !clicked && offset > 0) {
        const controller = restoreController = new AbortController();
        for (const event of ['pointerdown', 'touchstart', 'wheel', 'keydown']) addEventListener(event, () => controller.abort(), { once: true, passive: true, signal: controller.signal });
        Promise.resolve(rendered).then(() => {
          if (!controller.signal.aborted && current === hash) scrollTo(0, offset);
        }).catch(() => {}).finally(() => controller.abort());
      }
    }
    current = hash; clicked = false;
  }

  /* ---- back to top, and "/" to search ---- */
  const topBtn = document.getElementById('top');
  addEventListener('scroll', () => { topBtn.hidden = scrollY < 900; }, { passive: true });
  topBtn.onclick = () => { scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); view.focus({ preventScroll: true }); };
  addEventListener('keydown', e => {
    if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input,select,textarea')) return;
    const box = $('input[type=search]'); if (box) { e.preventDefault(); box.focus(); box.select(); }
  });

  (async () => {
    try {
      const [c, k, delta, formatLists] = await Promise.all([json('data/cards.json'), json('data/decks.json'), json('data/catalog_delta.json').catch(() => null), json('data/format_lists.json').catch(() => null)]);
      const catalog = new Map(c.cards.map(row => [row[0], row]));
      // Generated overlay is additive; never replace or discard the original deck artwork aliases.
      if (delta?.version === 1 && Array.isArray(delta.cards) && delta.texts && typeof delta.texts === 'object' && !Array.isArray(delta.texts)
          && delta.cards.every(row => Array.isArray(row) && row.length === 12 && Number.isSafeInteger(row[0]) && row[0] > 0)
          && delta.cards.every(row => c.aliases[row[0]] == null || c.aliases[row[0]] === row[0])) {
        S.catalogDelta = delta;
        for (const row of delta.cards) catalog.set(row[0], row);
      }
      S.cards = [...catalog.values()].sort((a,b) => a[0]-b[0]).map(([id, name, type, race, attribute, level, atk, def, price, tcg, ocg, points]) => ({ id, name, type, race, attribute, level, atk, def, price: price || null, tcg, ocg, points, norm: L.normalize(name) }));
      for (const x of S.cards) S.byId.set(x.id, x);
      S.aliases = c.aliases;
      // Only override explicit verified restricted/pointed rows; never infer unlisted status.
      if (formatLists?.version === 1 && formatLists.formats) {
        S.formatLists = formatLists; S.formatLimits = {};
        for (const fmt of FORMATS) {
          const source = formatLists.formats[fmt], rows = source?.rows;
          if (!Array.isArray(rows) || !rows.length || !rows.every(r => Array.isArray(r) && r.length === 2 &&
            Number.isSafeInteger(r[0]) && r[0] > 0 && Number.isSafeInteger(r[1]) &&
            (fmt === 'Genesys' ? r[1] > 0 : r[1] >= 0 && r[1] <= 2)) ||
            new Set(rows.map(r => r[0])).size !== rows.length) continue;
          S.formatLimits[fmt] = new Map(rows);
        }
      }
      S.events = k.events.map(([name, date, format]) => ({ name, date, format }));
      S.decks = k.decks.map(([id, event, player, archetype, placement, url, headArt, tileArt, ...parts]) => {
        const images = new Map(), [main, extra, side] = parts.map(a => { const m = new Map(); for (let i = 0; i < a.length; i += 2) { const cid = c.aliases[a[i]] ?? a[i]; if (cid !== a[i]) images.set(cid, a[i]); m.set(cid, (m.get(cid) || 0) + a[i + 1]); } return m; });
        return { id, event, player, archetype, placement, url, headArt, tileArt, main, extra, side, images, rawParts: parts, search: L.normalize([player, archetype, S.events[event].name].join(' ')) };
      });
      S.latest = S.events.reduce((m, e) => e.date > m ? e.date : m, '');
      const provenance = S.catalogDelta?.sources || {};
      const cardDate = `Cards ${date(provenance.catalog_date || k.snapshot)}`;
      const formatDate = `Format fields ${date(provenance.format_date || k.snapshot)}${provenance.prior_fields_retained ? ' (partial)' : ''}`;
      const foot = document.getElementById('snap');
      foot.textContent = `${count(S.cards.length, 'card')} · ${count(S.decks.length, 'deck')} · ${cardDate} · ${formatDate} · Tournaments through ${date(S.latest)}.`;
      foot.title = `Catalog and format content dates, not live availability. ${provenance.catalog_version ? 'YGOPRODeck catalog version ' + provenance.catalog_version + '. ' : ''}${provenance.prior_fields_retained ? 'Some unverified prior fields retained. ' : ''}Tournament dataset remains its separate saved export.`;
      addEventListener('hashchange', () => route(true)); route();
    } catch (e) { console.error(e); set('<h2 class="sub">Deck Lab couldn\'t load</h2><p class="caption">The card data didn\'t download. Check your connection and reload the page.</p>'); }
  })();
})();
