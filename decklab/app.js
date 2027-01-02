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
    ui: { cards: { fmt: 'TCG', q: '', searchIn: 'Name', section: 'all', attribute: '', race: '', scale: '', atk: '', def: '', monsterFiltersOpen: false, pointsCap: '', limit: '' }, banlist: { fmt: 'TCG', q: '', page: 0, sort: '' }, types: { fmt: 'TCG', q: '', page: 0, sort: '', period: '30' }, events: { fmt: 'TCG', q: '', page: 0, period: 'all', kind: '' }, band: 0, marketQuery: '', homeCards: 'Rising' } };
  const version = new URL(document.currentScript.src).search; // set by source/stamp.py
  const json = async url => { const r = await fetch(url + version); if (!r.ok) throw Error(`${r.status} from ${url}`); return r.json(); };
  let textJob; const texts = () => textJob ||= json('data/text.json').then(base => { if (!base || typeof base !== 'object' || Array.isArray(base)) throw Error('Invalid card text'); return {...base, ...(S.catalogDelta?.texts || {})}; }).catch(e => { textJob = null; throw e; });
  let effectIndex, effectJob;
  const effects = () => effectJob ||= texts().then(text => effectIndex = L.cardTextIndex(text)).catch(e => { effectJob = null; throw e; });
  let finderJob; const finder = () => finderJob ||= texts().then(text => L.cardFinder(S.cards, text)).catch(e => { finderJob = null; throw e; });
  const findsShown = new Map(); // how far each card's lists were opened, for Back
  let homeJob; const home = () => homeJob ||= json('data/home.json').then(h => S.home = h).catch(e => { homeJob = null; throw e; });
  // Market prices are a daily server-generated TCGCSV snapshot, never fetched from TCGCSV by the browser.
  let pricesJob;
  const currentPrices = () => pricesJob ||= json('data/market_prices.json').then(p => {
    if (p?.version !== 1 || !Array.isArray(p.rows) || !Number.isFinite(Date.parse(p.updated_at))) throw Error('Invalid market snapshot');
    return S.marketPrices = p;
  }).catch(() => { pricesJob = null; return null; });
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
  let paper = null; // { deck, title, details } for the deck on this page
  const sheet = document.getElementById('paper');
  addEventListener('beforeprint', () => {
    document.body.classList.toggle('has-paper', !!paper);
    if (!paper) return;
    sheet.innerHTML = `<h1>${esc(paper.title)}</h1><p>${esc(paper.details)}</p><div>${L.paperList(paper.deck, S.byId).map(([label, total, rows]) => `<section><h2>${label}<b>${total}</b></h2><ul>${rows.map(([name, n]) => `<li><b>${n}</b>${esc(name)}</li>`).join('')}</ul></section>`).join('')}</div>`;
  });

  /* ---- cards ---- */
  const forbiddenSymbol = '<svg class="ban-symbol" width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="8" cy="8" r="6"/><path d="M3.75 12.25 12.25 3.75" stroke-linecap="round"/></svg>';
  const statusBadge = (kind, label, value) => `<span class="ban-badge ${kind}" role="img" aria-label="${esc(label)}" title="${esc(label)}">${value === '⊘' ? forbiddenSymbol : esc(value)}</span>`;
  const statusValue = (c, fmt) => c ? S.formatLimits?.[fmt]?.get(c.id) ?? (S.formatReleased?.[fmt]?.has(c.id) ? 3 : fmt === 'Genesys' ? c.points : fmt === 'OCG' ? c.ocg : c.tcg) : null;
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
  const item = (id, fmt, mark, label = '', image = id, note = '') => `<a class="ygo-item" href="#card/${id}" data-card="${id}" data-img="${image}"><span class="ygo-art"><img src="${IMG}cards_small/${image}.jpg" alt="" width="168" height="246" loading="lazy" decoding="async">${badge(S.byId.get(id), fmt)}${mark}</span><span class="ygo-name">${esc(nameOf(id))}${label}</span>${note}</a>`;
  const shareLabel = share => share == null ? '' : `<span class="usage-label">${share < 1 ? Math.min(99, Math.round(share * 100)) : 100}%</span>`;
  const trendLabel = ({ before, after, change }, part = share => share ? `${Math.max(1, Math.round(share * 100))}%` : '0%') => `<span class="usage-label">${part(before)} → <b class="${change > 0 ? 'up' : 'down'}">${part(after)}</b></span>`;
  const deckGrid = (m, fmt, images, shares) => `<div class="ygo-grid">${[...m].map(([id, n]) => item(id, fmt, `<span class="ygo-qty">${n}x</span>`, shareLabel(shares?.get(id)), images?.get(id))).join('')}</div>`;

  const sectionName = section => section[0].toUpperCase() + section.slice(1);
  /** Draw five random Main Deck cards, then one at a time. Picked starters show the odds of opening any of them. */
  function handPanel(main, fmt, images) {
    const starters = new Set();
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
      button.setAttribute('aria-pressed', on); showOdds();
    };
    clear.onclick = () => {
      starters.clear(); panel.querySelectorAll('[data-starter]').forEach(b => b.setAttribute('aria-pressed', false));
      showOdds(); panel.querySelector('[data-starter]')?.focus({ preventScroll: true });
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

  const filters = (state, label, hint, all, multi = false) => `<div class="filters"><div class="field">Format<div class="seg" role="group" aria-label="Format">${[...FORMATS, ...(all ? ['All'] : [])].map(f => `<button data-fmt="${f}" aria-pressed="${f === state.fmt}">${f}</button>`).join('')}</div></div><label class="field">${label}<input type="search" id="q" placeholder="${hint}" value="${esc(state.q)}" maxlength="128"${multi ? ' aria-label="' + esc(label) + '" aria-describedby="multi-search-hint"' : ''}>${multi ? '<small id="multi-search-hint" class="caption">Join terms: Ash + Droll</small>' : ''}</label></div><div id="out"></div>`;
  const bind = (state, draw) => {
    const fmts = view.querySelectorAll('[data-fmt]'); fmts.forEach(b => b.onclick = () => { state.fmt = b.dataset.fmt; state.page = 0; fmts.forEach(x => x.setAttribute('aria-pressed', x === b)); draw(); });
    $('#q').oninput = e => { state.q = e.target.value; state.page = 0; draw(); }; draw();
  };
  const pager = (state, total, per) => { const n = Math.ceil(total / per); return n > 1 ? `<div class="pager"><button class="btn" data-step="-1" ${state.page ? '' : 'disabled'}>← Previous</button><span class="caption">Page ${state.page + 1} of ${n}</span><button class="btn" data-step="1" ${state.page + 1 < n ? '' : 'disabled'}>Next →</button></div>` : ''; };
  const step = (box, state, draw) => box.querySelectorAll('[data-step]').forEach(b => b.onclick = () => { state.page += +b.dataset.step; draw(); box.scrollIntoView({ block: 'start' }); });

  const popularity = new Map();
  function popular(fmt, section = 'all') {
    const key = fmt + ' ' + section;
    if (!popularity.has(key)) popularity.set(key, L.mostPlayed(S.decks.filter(d => ev(d).format === fmt), section));
    return popularity.get(key);
  }
  const closeCards = (text, from, fmt) => L.closestNames(text, from, c => c.name, c => popular(fmt).seen.get(c.id) || 0);
  const closeTypes = (text, ds) => L.closestNames(text, grouped(ds), g => g[0].archetype, g => g.length);
  const spreads = new Map();
  /** How many deck types play each card in a format. */
  function typeCounts(fmt, section) {
    const key = fmt + ' ' + section;
    if (!spreads.has(key)) spreads.set(key, L.deckTypesPlaying(S.decks.filter(d => ev(d).format === fmt), section));
    return spreads.get(key);
  }
  const monthShare = r => r.share == null ? '–' : r.used && r.share < .005 ? '<1%' : Math.round(r.share * 100) + '%';
  const monthName = r => new Date(r.month + '-15T12:00:00').toLocaleDateString('en-US', { month: 'short' });
  /** Bars for how often recorded decks matched each month. Nothing when there's too little to compare. */
  function monthBars(fmt, matches, decks = S.decks, since = '', end = S.latest) {
    const rows = L.useByMonth(decks, ev, end, fmt, matches).filter(r => !since || r.month >= since.slice(0, 7)), top = Math.max(...rows.map(r => r.share || 0));
    if (!top || rows.filter(r => r.share != null).length < 3) return '';
    return `<figure class="by-month"><figcaption class="caption">Share of recorded ${fmt} decks by month</figcaption><ol>${rows.map(r => `<li title="${r.share == null ? 'Too few decks' : `${r.used} of ${count(r.total, 'deck')}`}"><b>${esc(monthShare(r))}</b><i style="height:${Math.round((r.share || 0) / top * 72)}px"></i><span>${monthName(r)}</span></li>`).join('')}</ol></figure>`;
  }
  const inPool = (c, fmt) => statusValue(c, fmt) != null;
  const ocgOnly = c => L.isOcgOnly(statusValue(c, 'TCG'), statusValue(c, 'OCG'), popular('TCG').seen.get(c.id));
  const KINDS = Object.fromEntries(L.CARD_KINDS.map(([, name, is]) => [name, is]));
  const trendsFor = new Map(), trendSamples = new Map();
  const debutPeriods = new Map(), newFor = new Map();
  function debutPeriod(fmt) {
    if (!debutPeriods.has(fmt)) debutPeriods.set(fmt, L.recordedDebutPeriod(S.decks, ev, fmt));
    return debutPeriods.get(fmt);
  }
  const newCards = (fmt, section) => {
    const key = fmt + ' ' + section, period = debutPeriod(fmt);
    if (!newFor.has(key)) newFor.set(key, period ? L.newCards(period.history, ev, period.start, fmt, section) : null);
    return newFor.get(key);
  };
  // Both 30-day windows end at this format's latest recorded day, not
  // another format's newer result. Sections use the same list denominator.
  function cardTrendSample(fmt) {
    if (!trendSamples.has(fmt)) {
      const sample = L.recordedPeriod(S.decks, ev, fmt, 60), current = sample && L.recordedPeriod(sample.decks, ev, fmt, 30);
      trendSamples.set(fmt, current ? { sample,
        prior: { start: sample.start, end: new Date(Date.parse(current.start + 'T00:00:00Z') - 864e5).toISOString().slice(0, 10), total: sample.decks.length - current.decks.length },
        recent: { start: current.start, end: current.end, total: current.decks.length }
      } : null);
    }
    return trendSamples.get(fmt);
  }
  const cardTrends = (fmt, section) => {
    const key = fmt + ' ' + section, window = cardTrendSample(fmt);
    if (!trendsFor.has(key)) trendsFor.set(key, window ? L.cardTrends(window.sample.decks, ev, window.sample.end, fmt, section) : null);
    return trendsFor.get(key);
  };
  const SECTIONS = { all: 'Any', main: 'Main Deck', extra: 'Extra Deck', side: 'Side Deck' };
  const MOST_TYPES = 'Most deck types', NEW_CARDS = 'New in decks', RECENT_PLAYED = 'Most played · 30 days';
  const recentFor = new Map();
  function recentPopular(fmt, section) {
    const key = fmt + ' ' + section;
    if (!recentFor.has(key)) recentFor.set(key, L.recentMostPlayed(S.decks, ev, fmt, section));
    return recentFor.get(key);
  }
  const dateRange = (start, end) => (start.slice(0, 4) === end.slice(0, 4) ? new Date(start + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : date(start)) + '–' + date(end);
  function debutCaption(fmt) {
    const p = debutPeriod(fmt);
    return p ? ` · ${dateRange(p.start, p.end)} · ${count(p.decks.length, 'deck')}` : '';
  }
  function cardTrendCaption(fmt, section) {
    const window = cardTrendSample(fmt);
    if (!window) return '';
    const span = p => `${dateRange(p.start, p.end)} (${count(p.total, 'deck')})`;
    return ` · Share of recorded decks${section === 'all' ? '' : ' · ' + SECTIONS[section]} · ${span(window.prior)} → ${span(window.recent)}`;
  }
  const TREND = { Rising: 1, Falling: -1 }, STATS = { 'ATK: high to low': 'atk', 'ATK: low to high': 'atk', 'DEF: high to low': 'def', 'DEF: low to high': 'def' };
  const SORTS = { 'Most played': null, [RECENT_PLAYED]: null, [MOST_TYPES]: null, Rising: null, Falling: null, [NEW_CARDS]: null, 'Name A–Z': (a, b) => a.name.localeCompare(b.name), 'Price: high to low': (a, b) => (b.price ?? -1) - (a.price ?? -1), 'Price: low to high': (a, b) => (a.price ?? 1e9) - (b.price ?? 1e9), ...Object.fromEntries(Object.entries(STATS).map(([name, stat]) => [name, (a, b) => L.compareMonsterStats(a, b, stat, name.endsWith('low to high'))])) };
  const cardSearchVisits = new Map();
  function cards() {
    const linked = location.hash.match(/^#cards\/(.+)/)?.[1];
    // Keep a separate search (including the expanded results) for each
    // history entry. Ordinary new visits start with the last search.
    let visit = history.state?.decklabCardSearchVisit;
    if (linked || typeof visit !== 'string' || !cardSearchVisits.has(visit)) {
      visit = `${visitPrefix}:${++visitSerial}`;
      history.replaceState({ ...history.state, decklabCardSearchVisit: visit }, '', '#cards');
    }
    const st = cardSearchVisits.get(visit) || { ...S.ui.cards };
    S.ui.cards = st; cardSearchVisits.set(visit, st);
    const monsters = S.cards.filter(c => /Monster/.test(c.type));
    const unique = values => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
    const values = pick => unique(monsters.map(pick));
    // Common inclusive thresholds live in the same dropdown as exact values,
    // keeping the existing compact monster filter layout.
    const bounds = [500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000];
    const statChoices = key => [
      ['At most', bounds.map(n => [`max:${n}`, `${n} or less`])],
      ['At least', bounds.map(n => [`min:${n}`, `${n} or more`])],
      ['Exact', values(c => L.monsterStat(c, key)).map(n => [n, n])]
    ];
    const statValues = key => statChoices(key).flatMap(([, entries]) => entries.map(([value]) => value));
    if (linked) {
      const search = L.readCardSearch(linked, { fmt: FORMATS, searchIn: ['Name', 'Card text'], kind: Object.keys(KINDS), sort: Object.keys(SORTS), section: Object.keys(SECTIONS),
        limit: ['0', '1', '2', '3', 'ocg'], pointsCap: ['0', '5', '10', '15', '20', '25', '30', '50', '100'], attribute: values(c => c.attribute), race: values(c => c.race), scale: values(L.monsterScale), atk: statValues('atk'), def: statValues('def') });
      if (search) Object.assign(st, search, { page: 0, monsterFiltersOpen: !!(search.attribute || search.race || search.scale || search.atk || search.def) });
    }
    set(filters(st, 'Search cards', 'Card name or ID'));
    const pick = (id, label, all, now) => `<label class="field">${label}<select id="${id}">${all.map(k => `<option${k === now ? ' selected' : ''}>${k}</option>`).join('')}</select></label>`;
    const search = $('.filters > label'), searchWrap = document.createElement('div');
    searchWrap.className = 'card-search';
    search.before(searchWrap); searchWrap.append(search);
    searchWrap.insertAdjacentHTML('beforeend', pick('search-in', 'Search in', ['Name', 'Card text'], st.searchIn));
    const syncSearch = () => { $('#q').placeholder = st.searchIn === 'Card text' ? 'banish + draw 2 cards' : 'Card name or ID'; };
    syncSearch();
    $('.filters').insertAdjacentHTML('afterend', `<div class="refine"><label class="field">Card type<select id="kind"><option>All cards</option>${[...new Set(L.CARD_KINDS.map(k => k[0]))].map(group => { const options = L.CARD_KINDS.filter(k => k[0] === group).map(([, k]) => `<option${k === st.kind ? ' selected' : ''}>${k}</option>`).join(''); return group ? `<optgroup label="${group}">${options}</optgroup>` : options; }).join('')}</select></label>${pick('sort', 'Sort by', Object.keys(SORTS), st.sort)}<label class="field">Played in<select id="section">${Object.entries(SECTIONS).map(([key, label]) => `<option value="${key}"${key === st.section ? ' selected' : ''}>${label}</option>`).join('')}</select></label></div>`);
    const monsterKeys = ['attribute', 'race', 'scale', 'atk', 'def'];
    const monsterPick = (key, label, values) => `<label class="field">${label}<select id="monster-${key}"><option value="">Any</option>${values.map(v => `<option value="${esc(v)}"${v === st[key] ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></label>`;
    const statPick = (key, label) => `<label class="field">${label}<select id="monster-${key}"><option value="">Any</option>${statChoices(key).map(([group, entries]) => `<optgroup label="${group}">${entries.map(([value, title]) => `<option value="${esc(value)}"${value === st[key] ? ' selected' : ''}>${esc(title)}</option>`).join('')}</optgroup>`).join('')}</select></label>`;
    const pointsCaps = [0, 5, 10, 15, 20, 25, 30, 50, 100];
    if (!pointsCaps.map(String).includes(st.pointsCap)) st.pointsCap = '';
    const limits = ['Forbidden', 'Limited', 'Semi-Limited', 'Unlimited'];
    if (!['', '0', '1', '2', '3', 'ocg'].includes(st.limit)) st.limit = '';
    const ocgOption = new Option('OCG only', 'ocg');
    $('.refine').insertAdjacentHTML('beforeend', `<label class="field format-search-filter" id="card-limit-field" hidden>Restriction<select id="card-limit"><option value="">Any</option>${limits.map((label, n) => `<option value="${n}"${st.limit === String(n) ? ' selected' : ''}>${label}</option>`).join('')}</select></label><label class="field format-search-filter" id="genesys-point-field" hidden>Max points per copy<select id="genesys-points"><option value="">Any</option>${pointsCaps.map(n => `<option value="${n}"${st.pointsCap === String(n) ? ' selected' : ''}>${n}</option>`).join('')}</select></label>`);
    $('.refine').insertAdjacentHTML('afterend', `<details class="data-details monster-filters"${st.monsterFiltersOpen ? ' open' : ''}><summary>Monster filters<span id="monster-filter-count"></span></summary><div class="refine monster-filter-fields">${monsterPick('attribute', 'Attribute', unique(monsters.map(c => c.attribute)))}${monsterPick('race', 'Monster type', unique(monsters.map(c => c.race)))}${monsterPick('scale', 'Level / Rank / Link', unique(monsters.map(L.monsterScale)))}${statPick('atk', 'ATK')}${statPick('def', 'DEF')}<button class="btn" id="monster-clear" type="button">Reset monsters</button></div></details>`);
    const monsterPanel = $('.monster-filters');
    monsterPanel.insertAdjacentHTML('afterend', '<div class="card-reset" hidden><button class="btn" id="card-link" type="button" aria-live="polite">Copy link</button><button class="btn" id="card-clear" type="button">Clear filters</button></div>');
    const clear = $('#card-clear'), resetRow = $('.card-reset');
    const updateMonsterControls = () => {
      const unavailable = /(Spells|Traps)$/.test(st.kind);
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
      if (st.fmt === 'OCG') $('#card-limit').append(ocgOption); else { ocgOption.remove(); if (st.limit === 'ocg') st.limit = ''; }
      $('#card-limit').value = st.limit;
      const onlyOcg = st.limit === 'ocg', limit = !genesys && st.limit !== '' && !onlyOcg ? Number(st.limit) : null;

      // Include remembered filters from the other format so a reset cannot leave a hidden restriction.
      const hasFilters = !!(st.q || st.searchIn !== 'Name' || (st.kind && st.kind !== 'All cards') ||
        (st.sort && st.sort !== 'Most played') || st.section !== 'all' || active || st.limit !== '' || st.pointsCap !== '');
      clear.hidden = !hasFilters;
      // A non-default format has a shareable ranking even without extra filters.
      // Only show Copy link when the URL represents the visible research.
      $('#card-link').hidden = !L.cardSearchLink(st);
      resetRow.hidden = clear.hidden && $('#card-link').hidden;
      const recent = st.sort === RECENT_PLAYED, recentPop = recent && recentPopular(st.fmt, st.section), q = L.normalize(st.q), pop = recentPop || popular(st.fmt, st.section), out = $('#out'), where = st.section === 'all' ? '' : ` ${SECTIONS[st.section]}s`, kind = KINDS[st.kind], sort = SORTS[st.sort], way = TREND[st.sort], statKey = STATS[st.sort], spread = st.sort === MOST_TYPES && typeCounts(st.fmt, st.section), fresh = st.sort === NEW_CARDS, debut = fresh && newCards(st.fmt, st.section), shown = 80 * ((st.page || 0) + 1);
      if (recent && !recentPop) { out.innerHTML = `<p class="caption" role="status">No dated ${st.fmt} decks.</p>`; return; }
      const byText = st.searchIn === 'Card text', hasQuery = byText ? !!st.q.trim() : !!q, matchName = L.cardNameMatcher(st.q, S.byId, S.aliases), matchText = byText && L.cardTextMatcher(st.q);
      if (byText && hasQuery && !effectIndex) {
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
      const mark = id => { const n = pop.seen.get(id); return n ? `<span class="usage-label">${count(n, 'deck')} · ${recent && n / pop.total < .01 ? '&lt;1' : Math.max(1, Math.round(n / pop.total * 100))}%</span>` : ''; };
      if (!hasQuery && !kind && !sort && !way && !spread && !fresh && !recent && !active && cap == null && limit == null && !onlyOcg) {
        const rankShown = 32 * ((st.page || 0) + 1), remaining = pop.ranked.length - rankShown;
        out.innerHTML = `<h2 class="sub" style="margin-top:0">Most played · ${st.fmt}${where}</h2><div class="ygo-grid">${pop.ranked.slice(0, rankShown).map(([id], i) => item(id, st.fmt, `<span class="ygo-rank" role="img" aria-label="Popularity rank ${i + 1}">#${i + 1}</span>`, mark(id))).join('')}</div>${remaining > 0 ? `<div class="pager"><button class="btn" id="more">Show ${Math.min(32, remaining)} more</button></div>` : ''}`;
        if ($('#more')) $('#more').onclick = () => { st.page = (st.page || 0) + 1; draw(); view.querySelectorAll('#out .ygo-item')[rankShown]?.focus({ preventScroll: true }); };
        return;
      }
      const recentRank = recent && new Map(pop.ranked.map(([id], i) => [id, i]));
      const played = (a, b) => recent ? recentRank.get(a.id) - recentRank.get(b.id) : (pop.seen.get(b.id) || 0) - (pop.seen.get(a.id) || 0) || a.name.localeCompare(b.name);
      const trends = way && cardTrends(st.fmt, st.section), moved = c => way * (trends.get(c.id)?.change || 0);
      if ((way && !trends) || (fresh && !debut)) { out.innerHTML = `<p class="caption" role="status">${fresh ? `Not enough ${st.fmt} history.${debutCaption(st.fmt)}` : `Not enough recent ${st.fmt} decks.${cardTrendCaption(st.fmt, st.section)}`}</p>`; return; }
      const fits = c => (!(where || recent) || pop.seen.has(c.id)) && (!way || moved(c) > 0) && (!spread || spread.has(c.id)) && (!debut || debut.has(c.id)) && (!statKey || L.hasMonsterStat(c, statKey)) && (recent || inPool(c, st.fmt)) && (cap == null || L.matchesGenesysPoints(c, statusValue(c, st.fmt), cap)) && (limit == null || L.matchesCardLimit(statusValue(c, st.fmt), limit)) && (!onlyOcg || ocgOnly(c)) && (!kind || kind(c)) && L.matchesMonsterFilters(c, st);
      let f = S.cards.filter(c => (!hasQuery || (byText ? matchText(effectIndex.get(c.id)) : matchName(c))) && fits(c)).sort((a, b) => way ? moved(b) - moved(a) || played(a, b) : spread ? spread.get(b.id) - spread.get(a.id) || played(a, b) : sort ? sort(a, b) || played(a, b) : q && !byText ? (b.norm === q) - (a.norm === q) || b.norm.startsWith(q) - a.norm.startsWith(q) || played(a, b) : played(a, b));
      // Only a name no card has gets suggestions. If the filters hid it, say so instead.
      const near = q && !byText && !f.length && !S.cards.some(matchName) ? closeCards(st.q, S.cards.filter(fits), st.fmt) : [];
      if (near.length) f = near;
      const price = c => debut ? `<span class="usage-label">${count(debut.get(c.id), 'deck')}</span>` : spread ? `<span class="usage-label">${count(spread.get(c.id), 'deck type')}</span>` : way ? trendLabel(trends.get(c.id)) : statKey ? `<span class="usage-label">${statKey.toUpperCase()} ${L.monsterStat(c, statKey) || '?'}</span>` : /^Price/.test(st.sort) ? `<span class="usage-label">${c.price != null ? money(c.price) : 'No price'}</span>` : mark(c.id);
      out.innerHTML = `<p class="caption" role="status" style="margin-bottom:14px">${f.length > shown ? `Showing ${shown} of ${f.length.toLocaleString('en-US')} cards` : near.length ? 'Did you mean' : f.length ? count(f.length, 'card') : `No ${st.fmt} matches. Try another search or filter.`}${/^Price/.test(st.sort) ? ' · Catalog estimates in USD' : recent ? ` · ${dateRange(recentPop.start, recentPop.end)} · ${count(recentPop.total, 'deck')}` : fresh ? ` · First recorded${debutCaption(st.fmt)}` : way ? cardTrendCaption(st.fmt, st.section) : ''}</p><div class="ygo-grid">${f.slice(0, shown).map(c => item(c.id, st.fmt, '', price(c))).join('')}</div>${f.length > shown ? '<div class="pager"><button class="btn" id="more">More cards</button></div>' : ''}`;
      if ($('#more')) $('#more').onclick = () => { st.page = (st.page || 0) + 1; draw(); view.querySelectorAll('#out .ygo-item')[shown]?.focus({ preventScroll: true }); };
    };
    $('#card-limit').onchange = e => { st.limit = e.target.value; st.page = 0; draw(); };
    $('#genesys-points').onchange = e => { st.pointsCap = e.target.value; st.page = 0; draw(); };
    $('#search-in').onchange = e => { st.searchIn = e.target.value; st.page = 0; failed = false; syncSearch(); draw(); };
    for (const k of ['kind', 'sort', 'section']) $('#' + k).onchange = e => { st[k] = e.target.value; st.page = 0; draw(); };
    for (const k of monsterKeys) $('#monster-' + k).onchange = e => { st[k] = e.target.value; st.page = 0; draw(); };
    clear.onclick = () => {
      Object.assign(st, {q: '', searchIn: 'Name', kind: 'All cards', sort: 'Most played', section: 'all',
        attribute: '', race: '', scale: '', atk: '', def: '', monsterFiltersOpen: false, limit: '', pointsCap: '', page: 0});
      for (const [id, value] of Object.entries({q: '', 'search-in': st.searchIn, kind: st.kind, sort: st.sort,
        section: st.section, 'card-limit': '', 'genesys-points': ''})) $('#' + id).value = value;
      for (const key of monsterKeys) $('#monster-' + key).value = '';
      monsterPanel.open = false; failed = false; syncSearch(); hidePeek(); draw(); $('#q').focus({preventScroll: true});
    };
    $('#card-link').onclick = async e => {
      const b = e.currentTarget;
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#cards/${L.cardSearchLink(st)}`); b.textContent = 'Copied'; } catch (_) { b.textContent = 'Copy failed'; }
      setTimeout(() => { b.textContent = 'Copy link'; }, 2000);
    };
    $('#monster-clear').onclick = () => {
      for (const k of monsterKeys) { st[k] = ''; $('#monster-' + k).value = ''; }
      st.page = 0; draw(); $('#monster-attribute').focus({ preventScroll: true });
    };
    bind(st, draw);
  }
  const cardUsage = new Map(), cardVisits = new Map(), cardListContexts = new WeakMap();
  // Different visits to the same card can come from different formats. A
  // history entry keeps its own view, while ordinary links keep the last view.
  const visitPrefix = Math.random().toString(36); let visitSerial = 0;
  const newCardVisit = (id, fmt, market = null) => ({ id: +id, key: `${visitPrefix}:${++visitSerial}`, fmt: FORMATS.includes(fmt) ? fmt : '', market });
  async function card(id) {
    const linked = location.hash.match(/^#card\/(\d+)\/usage\?(.*)$/);
    if (linked) id = linked[1];
    const c = S.byId.get(+id); if (!c) return missing('Card not found', 'cards', 'Card Search');
    const lv = /Link/.test(c.type) ? 'Link' : /XYZ/.test(c.type) ? 'Rank' : 'Level', stat = v => v == null || v < 0 ? '?' : v;
    const facts = [c.type, c.attribute, c.race, /Monster/.test(c.type) && c.level != null ? `${lv} ${c.level}` : '', /Monster/.test(c.type) ? `ATK ${stat(c.atk)}${lv === 'Link' ? '' : ` / DEF ${stat(c.def)}`}` : ''].filter(Boolean).join(' · ');
    const plays = d => d.main.has(c.id) || d.extra.has(c.id) || d.side.has(c.id), using = S.decks.filter(plays);
    const preferred = FORMATS.reduce((best, f) => (popular(f).seen.get(c.id) || 0) > (popular(best).seen.get(c.id) || 0) ? f : best);
    let visit = history.state?.decklabCardVisit;
    if (linked || visit?.id !== c.id || typeof visit.key !== 'string') {
      visit = newCardVisit(c.id);
      history.replaceState({ ...history.state, decklabCardVisit: visit }, '', linked ? '#card/' + c.id : location.href);
    }
    const previous = cardUsage.get(c.id);
    const state = linked ? L.readCardUsageLink(linked[2], preferred) : cardVisits.get(visit.key) || (() => {
      const next = previous ? { ...previous, lists: { ...previous.lists } } : { fmt: preferred, page: 0, section: 'all', period: 'all', lists: { page: 0, open: false, sort: 'recent', q: '', qty: null } };
      if (FORMATS.includes(visit.fmt) && visit.fmt !== next.fmt) {
        next.fmt = visit.fmt; next.section = 'all'; next.page = 0; next.lists.page = 0; next.lists.qty = null;
      }
      return next;
    })();
    const periods = [['all', 'All recorded'], ['30', '30 days'], ['90', '90 days'], SINCE_LIST];
    if (using.length) { cardUsage.set(c.id, state); cardVisits.set(visit.key, state); }
    const returnHash = history.state?.decklabCardReturn;
    const returnRoute = typeof returnHash === 'string' ? returnHash.slice(1).split('/')[0] : '';
    const backLabels = {home:'Home', cards:'Cards', card:'Previous card', types:'Decks', type:'Deck type', compare:'Compare', deck:'Deck', events:'Events', event:'Event', market:'Market', banlist:'Lists'};
    const knownReturn = typeof returnHash === 'string' && returnHash.startsWith('#') && Object.hasOwn(backLabels, returnRoute);
    set(`<a class="btn back" href="${esc(knownReturn ? returnHash : '#cards')}">← ${knownReturn ? backLabels[returnRoute] : 'Cards'}</a><div class="card-page"><div><img src="${IMG}cards/${c.id}.jpg" alt="${esc(c.name)}" width="421" height="614"><div class="detail-price">${priceLabel('Catalog estimate (USD)', c.price != null ? money(c.price) : 'Unavailable')}</div></div>
      <div><h1>${esc(c.name)}</h1><p class="caption">${esc(facts)}</p><p class="card-text" id="t">Loading card text…</p>
      <div class="card-statuses">${FORMATS.map(f => `<div class="card-status">${f} ${badge(c, f, true) || 'Not available'}</div>`).join('')}</div></div></div>
      <section id="finds" hidden></section><section id="market-card-current" hidden></section><section id="market-card-sales" hidden></section><section class="card-usage"><h2 class="sub">Tournament usage</h2>${using.length ? `<div class="seg usage-formats" role="group" aria-label="Usage format">${FORMATS.map(f => `<button data-usage-fmt="${f}" aria-pressed="${f === state.fmt}">${f}</button>`).join('')}</div><div class="list-head"><p id="usage-window" class="caption"></p><label class="sort-pick">Period<select id="usage-period">${periods.map(([key, label]) => `<option value="${key}"${key === state.period ? ' selected' : ''}>${label}</option>`).join('')}</select></label></div>` : ''}<p id="usage-stat" class="caption" role="status"></p><div id="usage-sections"></div><div id="usage-copies" hidden></div><div class="list-share" hidden><button class="btn" id="usage-link" type="button" aria-live="polite">Copy usage link</button></div><details class="data-details card-tournament-lists" id="usage-list-panel" hidden${state.lists.open ? ' open' : ''}><summary>Tournament lists</summary><div class="list-head" id="usage-list-controls" hidden><button type="button" class="btn" id="usage-clear-qty" hidden>Clear copies</button><label class="field card-list-find"><input type="search" id="usage-list-find" aria-label="Filter tournament lists" placeholder="Player, deck, event or card" value="${esc(state.lists.q || '')}" maxlength="128" autocomplete="off"></label><label class="sort-pick">Sort<select id="usage-list-sort"><option value="recent">Recent</option><option value="finish">Best finish</option></select></label></div><p class="caption" id="usage-list-matches" role="status" hidden></p><div id="usage-lists" class="list-target"></div></details><div id="partners"></div><div id="usage-trend"></div><h3 class="sub" id="usage-decks" hidden>Played in</h3><div id="out"></div></section>`);
    const drawGroups = groups => {
      const out = $('#out');
      $('#usage-decks').hidden = !groups.length;
      out.innerHTML = groups.length ? typeTiles(groups.slice(state.page * 12, state.page * 12 + 12)) + pager(state, groups.length, 12) : '';
      updateUsageLink();
      step(out, state, () => drawGroups(groups));
    };
    const listPanel = $('#usage-list-panel'), listBox = $('#usage-lists');
    const listSort = $('#usage-list-sort'), listControls = $('#usage-list-controls');
    const usageLink = $('#usage-link');
    const usageLinkQuery = () => L.cardUsageLink({ ...state, lists: { ...state.lists,
      open: state.lists.open && !listPanel.hidden, qty: listPanel.hidden ? null : state.lists.qty } }, preferred);
    const updateUsageLink = () => { usageLink.parentElement.hidden = !using.length || !usageLinkQuery(); };
    usageLink.onclick = async () => {
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#card/${c.id}/usage?${usageLinkQuery()}`); usageLink.textContent = 'Copied'; }
      catch (_) { usageLink.textContent = 'Copy failed'; }
      setTimeout(() => { usageLink.textContent = 'Copy usage link'; }, 2000);
    };
    const listFind = $('#usage-list-find'), listMatches = $('#usage-list-matches');
    const listSummary = listPanel.querySelector('summary'), clearQty = $('#usage-clear-qty');
    listSort.value = state.lists.sort === 'finish' ? 'finish' : 'recent';
    let matchingLists = [], listDecks = [];
    const orderLists = () => {
      const q = state.lists.q || '', qty = state.lists.qty;
      const scoped = qty == null ? matchingLists : matchingLists.filter(d => L.recordedCardCopies(c.id, d, state.section) === qty);
      const results = L.normalize(q) ? scoped.filter(L.deckSearchMatcher(q, S.byId, S.aliases)) : scoped;
      listDecks = L.sortCardLists(results, ev, state.lists.sort);
    };
    const drawLists = () => {
      const st = state.lists, searching = !!L.normalize(st.q), filtered = searching || st.qty != null, active = listPanel.open && !listPanel.hidden;
      listSummary.textContent = st.qty == null ? 'Tournament lists' : `Tournament lists · ${st.qty}×`;
      clearQty.hidden = st.qty == null;
      clearQty.textContent = st.qty == null ? 'Clear copies' : `Clear ${st.qty}×`;
      view.querySelectorAll('[data-usage-qty]').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.usageQty === st.qty)));
      listControls.hidden = !active || (matchingLists.length < 2 && !filtered);
      listSort.closest('label').hidden = matchingLists.length < 2;
      listMatches.hidden = !active || !filtered;
      listMatches.textContent = filtered ? listDecks.length ? `${listDecks.length.toLocaleString('en-US')} of ${count(matchingLists.length, 'deck')}` : 'No matching decks.' : '';
      if (!active) { listBox.innerHTML = ''; cardListContexts.delete(listBox); updateUsageLink(); return; }
      cardListContexts.set(listBox, { version, ids: listDecks.map(d => d.id) });
      const per = 8;
      st.page = Math.min(st.page, Math.max(0, Math.ceil(listDecks.length / per) - 1));
      updateUsageLink();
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
    const chooseQty = qty => {
      state.lists.qty = qty; state.lists.page = 0; state.lists.open = true;
      listPanel.open = true; hidePeek(); orderLists(); drawLists();
      listSummary.focus({ preventScroll: true }); listSummary.scrollIntoView({ block: 'start' });
    };
    clearQty.onclick = () => chooseQty(null);
    listSort.onchange = () => {
      state.lists.sort = listSort.value; state.lists.page = 0; orderLists(); drawLists();
    };
    listFind.oninput = () => {
      state.lists.q = listFind.value; state.lists.page = 0; hidePeek(); orderLists(); drawLists();
    };
    listPanel.ontoggle = () => {
      if (!listPanel.isConnected || listPanel.hidden) return;
      state.lists.open = listPanel.open; drawLists();
    };
    const drawUsage = () => {
      syncListPeriod($('#usage-period'), state, 'all');
      const fmt = state.fmt, sample = L.recordedPeriod(S.decks, ev, fmt, Number(state.period));
      const since = state.period === 'list' ? listStart(fmt) : sample?.start;
      const ds = sample ? (state.period === 'list' ? sample.decks.filter(d => ev(d).date >= since) : sample.decks) : [];
      const range = $('#usage-window');
      if (range) range.textContent = sample ? `${date(since)} – ${date(sample.end)} · ${count(ds.length, 'deck')}` : '';
      const counts = L.cardSectionUsage(c.id, ds);
      const sections = ['main', 'extra', 'side'].filter(section => counts[section]);
      if (sections.length < 2 || !counts[state.section]) state.section = 'all';
      const section = state.section, matches = section === 'all' ? plays : d => d[section].has(c.id);
      const n = counts[section], share = n && Math.round(n / ds.length * 100);
      $('#usage-stat').textContent = !using.length ? 'No recorded tournament decks use this card.' : n ? `${share || '<1'}% of recorded ${fmt} decks · ${count(n, 'deck')}${section === 'all' ? '' : ' · ' + sectionName(section)}` : ds.length ? `No recorded ${fmt} decks use this card.` : `No recorded ${fmt} deck data.`;
      const sectionBox = $('#usage-sections');
      sectionBox.innerHTML = sections.length > 1 ? `<div class="usage-sections" role="group" aria-label="Card usage by deck section">${['all', ...sections].map(k => `<button class="btn" data-usage-section="${k}" aria-pressed="${k === section}">${sectionName(k)} <b>${counts[k].toLocaleString('en-US')}</b></button>`).join('')}</div>` : sections.length ? `<p class="caption usage-section-only">${sectionName(sections[0])} Deck</p>` : '';
      sectionBox.querySelectorAll('[data-usage-section]').forEach(b => b.onclick = () => {
        state.section = b.dataset.usageSection; state.page = 0; state.lists.page = 0; state.lists.qty = null;
        drawUsage();
        sectionBox.querySelector(`[data-usage-section="${state.section}"]`)?.focus({ preventScroll: true });
      });
      // Research only: proportions among lists that actually contain the card in this view.
      const copies = L.cardCopyCounts(c.id, ds, section), total = copies.reduce((sum, [, decks]) => sum + decks, 0);
      const copyBox = $('#usage-copies');
      // A copy selection is a filter on the list below, never on the statistics above.
      if (copies.length < 2 || !copies.some(([qty]) => qty === state.lists.qty)) state.lists.qty = null;
      copyBox.hidden = !total;
      copyBox.innerHTML = total ? `<p class="caption">Copies per matching deck</p><ul class="copy-counts">${copies.map(([qty, decks]) => {
        const rounded = +(100 * decks / total).toFixed(1);
        const percent = decks === total ? '100%' : rounded === 100 ? '>99.9%' : rounded === 0 ? '<0.1%' : rounded + '%';
        const detail = `${qty} ${qty === 1 ? 'copy' : 'copies'} in ${decks.toLocaleString('en-US')} of ${count(total, 'matching deck')}: ${percent}`;
        const contents = `<b>${qty}×</b> <span>${esc(percent)}</span><span class="copy-exact">${decks.toLocaleString('en-US')} deck${decks === 1 ? '' : 's'}</span>`;
        return `<li data-copies="${qty}" data-decks="${decks}" title="${esc(detail)}">${copies.length > 1 ? `<button type="button" class="btn copy-choice" data-usage-qty="${qty}" aria-pressed="${state.lists.qty === qty}" aria-label="Show ${esc(detail)}">${contents}</button>` : contents}</li>`;
      }).join('')}</ul>` : '';
      copyBox.querySelectorAll('[data-usage-qty]').forEach(b => b.onclick = () => {
        const qty = +b.dataset.usageQty;
        chooseQty(qty === state.lists.qty ? null : qty);
      });
      const partners = L.playedWith(c.id, ds, 8, section);
      $('#partners').innerHTML = partners.cards.length ? `<h3 class="sub">Often played with</h3><p class="caption usage-summary">In ${count(partners.using, `${fmt} deck`)} with this card</p><div class="ygo-grid">${partners.cards.map(p => item(p.id, fmt, '', `<span class="usage-label">${Math.round(p.share * 100)}%</span>`)).join('')}</div>` : '';
      $('#usage-trend').innerHTML = n ? monthBars(fmt, matches, ds, state.period === 'all' ? '' : since, sample.end) : '';
      const matchingDecks = ds.filter(matches);
      matchingLists = matchingDecks; orderLists();
      listPanel.hidden = !matchingLists.length;
      drawLists();
      const groups = grouped(matchingDecks);
      state.page = Math.min(state.page, Math.max(0, Math.ceil(groups.length / 12) - 1));
      drawGroups(groups);
    };
    const redrawFinds = [];
    view.querySelectorAll('[data-usage-fmt]').forEach(b => b.onclick = () => {
      state.fmt = b.dataset.usageFmt; state.section = 'all'; state.page = 0; state.lists.page = 0; state.lists.qty = null;
      view.querySelectorAll('[data-usage-fmt]').forEach(x => x.setAttribute('aria-pressed', x === b));
      drawUsage();
      redrawFinds.forEach(draw => draw());
    });
    const period = $('#usage-period');
    if (period) period.onchange = e => {
      state.period = e.target.value; state.page = 0; state.lists.page = 0; state.lists.qty = null;
      drawUsage();
    };
    drawUsage();
    if (knownReturn) $('.back').onclick = e => {
      // The return state is attached to the history entry made by an in-app card click.
      e.preventDefault();
      history.back();
    };
    const currentBox = $('#market-card-current');
    // Only an actual ranked-market row sets this visit's context. A direct
    // card link still shows the ordinary catalog order.
    const selectedPrinting = typeof visit.market?.product === 'string' && typeof visit.market?.set === 'string' ? visit.market : null;
    const marketReady = currentPrices().then(p => {
      if (!currentBox.isConnected) return;
      const rows = p ? p.rows.filter(r => r.card_id === c.id) : [];
      if (!rows.length && !selectedPrinting) return;
      const snapshot = priceSnapshot();
      const byName = new Map([[c.norm, c.id]]);
      const matches = selectedPrinting && p ? marketRows(selectedPrinting.product, selectedPrinting.set) : [];
      // Match the exact report product and set, not just a card name. Never
      // label a different card's quote as selected; keep every matched edition.
      const selected = matches.length && matches.every(r => r.card_id === c.id) ? matches : [];
      const chosen = new Set(selected);
      const others = rows.filter(r => !chosen.has(r));
      const row = r => {
        const product = marketProduct(r.product_name, byName);
        const variant = product.id !== c.id ? r.product_name : product.print;
        const meta = [r.number, r.rarity, r.edition, variant && priceNorm(variant) !== priceNorm(r.rarity) ? variant : ''].filter(Boolean);
        return `<li data-product-id="${Number(r.product_id)}"><span><b>${esc(r.set_name)}</b><small>${meta.map(esc).join(' · ')}</small>${productLink(r)}</span><strong aria-label="${esc(snapshot.label)}: ${esc(marketMoney(r.market_price))}">${esc(marketMoney(r.market_price))}</strong></li>`;
      };
      const list = (items, cls = '') => `<ul class="card-sales current-sales${cls}">${items.map(row).join('')}</ul>`;
      const selectedLabel = new Set(selected.map(r => r.product_id)).size > 1 ? 'Matching printings (multiple products)' : 'Selected printing';
      const context = selectedPrinting ? (selected.length
        ? `<h3 class="market-choice-label">${selectedLabel}</h3>${list(selected, ' selected-printings')}`
        : `<p class="caption market-choice-unavailable">Selected printing unavailable · ${esc(selectedPrinting.product)} · ${esc(selectedPrinting.set)}</p>`) : '';
      currentBox.innerHTML = `<h2 class="sub">Market prices</h2><p class="caption market-snapshot">${esc(snapshot.note)} · USD${p ? " · Matched printings" : ""}</p>${context}${others.length ? (selectedPrinting ? '<h3 class="market-choice-label">Other printings</h3>' : '') + list(others) : ''}${pricesAbout()}`;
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
    // Capture this visit's elements before loading the shared card text.
    const t = $('#t'), findsBox = $('#finds');
    try { t.textContent = (await texts())[c.id] || 'No card text recorded.'; } catch (_) { t.textContent = 'Card text could not be loaded.'; }
    const findsReady = finder().then(f => {
      if (!findsBox.isConnected) return;
      const played = id => FORMATS.reduce((n, fmt) => n + (popular(fmt).seen.get(id) || 0), 0);
      for (const [key, title, note, rows] of [['by', 'Searched by', 'Cards that can add this one from your Deck to your hand.', f.addedBy(c.id)], ['can', 'Can search', 'Cards this can add from your Deck to your hand.', f.canAdd(c.id)]]) {
        if (!rows.length) continue;
        const limits = findsBox.childElementCount ? '' : ' Text matches may be incomplete; check card conditions.', at = `${c.id} ${key}`, box = document.createElement('div');
        const sorted = rows.map(r => ({ ...r, played: played(r.id) })).sort((a, b) => b.how - a.how || b.played - a.played || a.id - b.id);
        const draw = () => {
          const shown = findsShown.get(at) || 8, left = sorted.length - shown;
          box.innerHTML = `<h2 class="sub">${title}</h2><p class="caption usage-summary">${note}${limits}</p><div class="ygo-grid">${sorted.slice(0, shown).map(r => item(r.id, state.fmt, '')).join('')}</div>${left > 0 ? `<button class="btn" data-more>Show ${left > 40 ? `40 of ${left.toLocaleString('en-US')} more` : `${left} more`}</button>` : ''}`;
          const more = box.querySelector('[data-more]');
          if (more) more.onclick = () => { findsShown.set(at, shown + 40); draw(); box.querySelectorAll('.ygo-item')[shown]?.focus({ preventScroll: true }); };
        };
        redrawFinds.push(draw); draw(); findsBox.append(box);
      }
      findsBox.hidden = !findsBox.childElementCount;
    }).catch(() => {}); // The rest of the page works without it.
    await Promise.allSettled([marketReady, salesReady, findsReady]);
  }

  /* ---- restriction and point lists ---- */
  const FORMAT_SOURCES = {
    TCG: ['https://www.yugioh-card.com/en/limited/', 'https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/tcg/current.vector.json'],
    OCG: ['https://www.yugioh-card.com/japan/event/limitregulation/', 'https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/ocg/current.vector.json'],
    Genesys: ['https://www.yugioh-card.com/en/genesys/', 'https://ygoprodeck.com/']
  };
  const banlistVisits = new Map();
  function banlist() {
    const linked = location.hash.match(/^#banlist\/filters\?(.*)$/);
    let visit = history.state?.decklabBanlistVisit;
    if (linked || typeof visit !== 'string' || !banlistVisits.has(visit)) {
      visit = `${visitPrefix}:${++visitSerial}`;
      history.replaceState({ ...history.state, decklabBanlistVisit: visit }, '', '#banlist');
    }
    const st = linked ? { ...L.readBanlistResearchLink(linked[1]), page: 0 } :
      banlistVisits.get(visit) || { ...S.ui.banlist, page: 0 };
    S.ui.banlist = st; banlistVisits.set(visit, st);
    set(`<h1 class="sub banlist-title">Ban Lists</h1><div class="filters banlist-filters"><div class="seg" role="group" aria-label="Format">${FORMATS.map(f => `<button data-fmt="${f}" aria-pressed="${f === st.fmt}">${f}</button>`).join('')}</div><input type="search" id="q" aria-label="Search lists" placeholder="Card name or ID" value="${esc(st.q)}" maxlength="128">${sortPick(st.sort, [['', 'Card type'], ['played', 'Most played'], ['drops', 'What changed']])}</div><div class="list-share" hidden><button type="button" class="btn" id="banlist-link" aria-live="polite">Copy link</button></div><div id="out"></div>`);
    const link = $('#banlist-link'), shareRow = $('.list-share');
    link.onclick = async () => {
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#banlist/filters?${L.banlistResearchLink(st)}`); link.textContent = 'Copied'; }
      catch (_) { link.textContent = 'Copy failed'; }
      setTimeout(() => { link.textContent = 'Copy link'; }, 2000);
    };
    $('#sort').onchange = e => { st.sort = e.target.value; $('#q').dispatchEvent(new Event('input')); };
    bind(st, () => {
      const out = $('#out'), fmt = st.fmt, source = S.formatLists?.formats?.[fmt];
      const otherFmt = fmt === 'TCG' ? 'OCG' : fmt === 'OCG' ? 'TCG' : null;
      const otherSource = otherFmt && S.formatLists?.formats?.[otherFmt];
      const differences = otherSource && L.restrictionDifferences(S.formatLimits?.[fmt], S.formatLimits?.[otherFmt]);
      const sort = $('#sort'), compareOption = sort.querySelector('[value="compare"]');
      if (differences && !compareOption) sort.add(new Option('Format differences', 'compare'));
      if (!differences) {
        compareOption?.remove();
        if (st.sort === 'compare') st.sort = '';
      }
      sort.value = st.sort;
      shareRow.hidden = !L.banlistResearchLink(st);
      const comparing = st.sort === 'compare';
      const [official, feed] = FORMAT_SOURCES[fmt];
      const officialLink = fmt === 'Genesys' && source?.effective === '2026-12-21' ?
        'https://yugiohblog.konami.com/2026/genesys/december-genesys-points-update/' :
        fmt === 'OCG' && source?.effective ? official + '?list=' + source.effective.slice(0,7).replace('-', '') : official;
      const links = `<a href="${officialLink}" target="_blank" rel="noopener">Official list ↗</a> · <a href="${feed}" target="_blank" rel="noopener">${fmt === 'Genesys' ? 'YGOPRODeck' : 'YAML Yugi'} ↗</a>`;
      if (!source || !S.formatLimits?.[fmt]) {
        out.innerHTML = `<p class="caption">List snapshot unavailable. ${links}</p>`; return;
      }
      const matchName = L.cardNameMatcher(st.q, S.byId, S.aliases), labels = ['Forbidden', 'Limited', 'Semi-Limited'], groups = new Map();
      // Compare the union of explicit differences. Absence in this format
      // is a separate group, never a catalog-inferred unlimited status.
      const allRows = comparing ? [...differences.keys()].map(id => [id, S.formatLimits[fmt].get(id) ?? null]) : source.rows;
      const rows = allRows.filter(([id]) => S.byId.has(id));
      const missing = allRows.length - rows.length;
      for (const [id, val] of rows) {
        if (!matchName(S.byId.get(id))) continue;
        if (!groups.has(val)) groups.set(val, []);
        groups.get(val).push(id);
      }
      const effective = source.effective ? 'Effective ' + date(source.effective) : 'Effective date not verified';
      const checked = fmt === 'Genesys' ? 'Provider ' + date(source.provider_date) : 'Checked ' + date(source.checked) + ' UTC';
      const typeLabels = ['Spells', 'Traps', 'Effect Monsters', 'Fusion Monsters', 'Synchro', 'Xyz', 'Link', 'Other'];
      // Main Deck normal, ritual, and pendulum monsters belong with Effect Monsters.
      const typeOrder = [2, 3, 4, 5, 6, 0, 1, 7], limitOrder = [1, 2, 0, null];
      const groupLabel = val => fmt === 'Genesys' ? count(val, 'point') : val == null ? 'Not listed in ' + fmt : labels[val];
      const groupId = val => 'list-group-' + (val ?? 'unlisted');
      const typeId = (val, kind) => groupId(val) + '-type-' + kind;
      const jumpButton = (target, label) => `<button class="list-jump" data-list-jump="${target}">${label}</button>`;
      const ordered = [...groups].sort((a,b) => fmt === 'Genesys' ? b[0] - a[0] : limitOrder.indexOf(a[0]) - limitOrder.indexOf(b[0]));
      const groupNav = fmt === 'Genesys'
        ? `<select class="list-point-picker" aria-label="Jump to point group"><option value="">Jump to points</option>${ordered.map(([val]) => `<option value="${groupId(val)}">${groupLabel(val)}</option>`).join('')}</select>`
        : `<div class="list-jumps list-limit-jumps" role="group" aria-label="Jump to restriction">${ordered.map(([val]) => jumpButton(groupId(val), groupLabel(val))).join('')}</div>`;
      const otherEffective = comparing && /^\d{4}-\d{2}-\d{2}$/.test(otherSource.effective || '') ? otherSource.effective : '';
      const otherDate = otherEffective ? date(otherEffective) : 'Date unverified';
      const compareOfficial = comparing && (otherFmt === 'OCG' && otherEffective ? FORMAT_SOURCES[otherFmt][0] + '?list=' + otherEffective.slice(0, 7).replace('-', '') : FORMAT_SOURCES[otherFmt][0]);
      const compareNote = comparing ? `<br><a href="${esc(compareOfficial)}" target="_blank" rel="noopener">${otherFmt} official list ↗</a> · ${esc(otherDate)}<br>Not listed means no entry in the saved list, not confirmed legal.` : '';
      const comparedIds = comparing ? [...groups.values()].flat() : [];
      const compareSummary = comparing ? `<p class="caption list-samples" role="status">${otherFmt} · ${esc(otherDate)} · ${count(comparedIds.length, 'difference')}${comparedIds.some(id => differences.get(id) == null || !S.formatLimits[fmt].has(id)) ? '<br>Not listed ≠ confirmed legal.' : ''}</p>` : '';
      const compareCard = id => {
        if (!comparing) return item(id, fmt, '');
        const n = differences.get(id);
        return item(id, S.formatLimits[fmt].has(id) ? fmt : otherFmt, '', '', id, `<span class="list-compare-status" data-other-limit="${n ?? 'unlisted'}">${otherFmt} · ${n == null ? 'Not listed' : labels[n]}</span>`);
      };
      const about = `<details class="list-about"><summary>${source.effective ? esc(date(source.effective)) : 'Date unverified'} · ${count(source.rows.length, 'card')} <span>Sources</span></summary><p class="caption">${esc(effective)} · ${esc(checked)}<br>${links}${compareNote}${fmt === 'Genesys' ? '<br>Positive points only; Links and Pendulums excluded.' : ''}</p></details>${missing ? '<p class="caption">Art unavailable for ' + count(missing, 'card') + '. See sources.</p>' : ''}`;
      out.innerHTML = about + compareSummary + (st.sort === 'played' ? playedOnList(fmt, [...groups.values()].flat()) : st.sort === 'drops' ? droppedOnList(fmt, source.effective, [...groups.values()].flat(), !st.q.trim()) : `${ordered.length ? groupNav + ordered.map(([val, ids]) => {
        const byType = new Map();
        for (const id of ids) {
          const kind = L.listTypeRank(S.byId.get(id)?.type);
          if (!byType.has(kind)) byType.set(kind, []);
          byType.get(kind).push(id);
        }
        const kinds = typeOrder.filter(kind => byType.has(kind));
        return `<section class="banlist-group" data-limit="${val ?? 'unlisted'}" aria-labelledby="${groupId(val)}"><h2 class="sub list-target" id="${groupId(val)}" tabindex="-1">${groupLabel(val)} <small>${ids.length}</small></h2><div class="list-jumps list-type-jumps" role="group" aria-label="Jump within ${groupLabel(val)}">${kinds.map(kind => jumpButton(typeId(val, kind), typeLabels[kind].replace(' Monsters', ''))).join('')}</div>${kinds.map(kind => {
          const cards = byType.get(kind).sort((a,b) => nameOf(a).localeCompare(nameOf(b), 'en', {sensitivity:'base'}) || a-b);
          return `<section class="banlist-type" data-kind="${kind}" aria-labelledby="${typeId(val, kind)}"><h3 class="list-target" id="${typeId(val, kind)}" tabindex="-1">${typeLabels[kind]} <small>${cards.length}</small></h3><div class="ygo-grid">${cards.map(compareCard).join('')}</div></section>`;
        }).join('')}</section>`;
      }).join('') : `<p class="caption" role="status">${comparing ? 'No matching differences.' : 'No matching cards.'}</p>`}`);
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

  const percent = share => share > 0 && share < .005 ? '<1%' : Math.round(share * 100) + '%';
  /** What a list changed: the deck types that fell or rose, then its cards that decks stopped playing. A search shows only cards. */
  function droppedOnList(fmt, effective, ids, withTypes) {
    const samples = effective && L.listSampleCounts(S.decks, ev, effective, fmt);
    if (!samples) return '<p class="caption" role="status">Effective date unverified.</p>';
    const caption = `<p class="caption list-samples">Recorded deck share · 60 days before and after ${date(effective)}<br>${count(samples.before, 'deck')} before · ${count(samples.after, 'deck')} after${Math.min(samples.before, samples.after) >= 10 ? ' · Not proof of cause.' : ''}</p>`;
    const drops = L.listDrops(S.decks, ev, effective, fmt, new Set(ids));
    if (!drops) return caption + `<p class="caption" role="status">Not enough ${fmt} decks under this list yet.</p>`;
    const { less, more } = withTypes ? L.listMoves(S.decks, ev, effective, fmt) : { less: [], more: [] };
    const group = (title, rows) => rows.length ? `<div class="compare-group"><h4>${title}</h4><ul>${rows.map(r => `<li><a href="${typeHref(r.archetype, fmt)}">${esc(r.archetype)}</a><span>${percent(r.before)} → <b>${percent(r.after)}</b></span></li>`).join('')}</ul></div>` : '';
    const types = less.length || more.length ? `<section class="card-moves list-moves"><h2 class="sub">Decks</h2><div class="compare-grid">${group('Played less', less)}${group('Played more', more)}</div></section><h2 class="sub">Cards played less</h2>` : '';
    return caption + types + (drops.length
      ? `<section class="banlist-type banlist-played banlist-drops"><div class="ygo-grid">${drops.map(c => item(c.id, fmt, '', `<span class="usage-label" role="img" aria-label="From ${esc(percent(c.before))} to ${esc(percent(c.after))} of decks">${esc(percent(c.before))} → ${esc(percent(c.after))}</span>`)).join('')}</div></section>`
      : '<p class="caption" role="status">No matching card fell by 5 points.</p>');
  }

  /** Listed cards that recent decks still play, most played first. */
  function playedOnList(fmt, ids) {
    const sample = recentPopular(fmt, 'all'), listed = new Set(ids);
    if (!sample) return `<p class="caption" role="status">Not enough recent ${fmt} decks.</p>`;
    const { start, end, total, seen, ranked } = sample;
    const played = ranked.filter(([id]) => listed.has(id));
    const caption = `<p class="caption list-played-samples">${total >= 10 && played.length ? count(played.length, 'card') + ' · ' : ''}${dateRange(start, end)} · share of ${count(total, 'deck')}</p>`;
    if (total < 10) return caption + `<p class="caption" role="status">Not enough recent ${fmt} decks.</p>`;
    const share = n => n > 0 && n / total < .01 ? '<1%' : percent(n / total);
    return caption + (played.length
      ? `<section class="banlist-type banlist-played"><div class="ygo-grid">${played.map(([id]) => item(id, fmt, `<span class="ygo-rank" role="img" aria-label="In ${esc(share(seen.get(id)))} of decks">${esc(share(seen.get(id)))}</span>`)).join('')}</div></section>`
      : `<p class="caption" role="status">No recent ${fmt} decks play a matching card.</p>`);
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
  const SINCE_LIST = ['list', 'Since the ban list'];
  /** The day a format's current list began, or null when no decks are recorded under it yet. */
  const listStart = fmt => { const day = S.formatLists?.formats?.[fmt]?.effective; return day && S.decks.some(d => ev(d).format === fmt && ev(d).date >= day) ? day : null; };
  // A single format uses its own latest recording; All compares one shared calendar range.
  function typePeriod(fmt, period) {
    const sample = L.recordedPeriod(S.decks, ev, fmt, Number(period));
    if (!sample) return null;
    if (period !== 'list') return sample;
    const start = listStart(fmt);
    return start ? { ...sample, start, decks: sample.decks.filter(d => ev(d).date >= start) } : null;
  }
  /** Offer "Since the ban list" only where it means something, and leave it when it doesn't. */
  function syncListPeriod(select, state, otherwise) {
    const option = select?.querySelector('[value="list"]'); if (!option) return;
    option.hidden = option.disabled = !listStart(state.fmt);
    if (option.disabled && state.period === 'list') state.period = otherwise;
    select.value = state.period;
  }
  const sortPick = (sort, choices) => `<label class="sort-pick">Sort by<select id="sort">${choices.map(([value, label]) => `<option value="${value}"${sort === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>`;
  const newTypesFor = new Map(); // Each format uses its own exact 30-day window.
  function isNew(ds) {
    const fmt = ev(ds[0]).format, p = debutPeriod(fmt);
    if (!newTypesFor.has(fmt)) newTypesFor.set(fmt, p ? L.newTypes(p.history, ev, p.start) : new Set());
    return newTypesFor.get(fmt).has(`${fmt}/${ds[0].archetype}`);
  }
  function debutTitle(fmt) {
    const p = debutPeriod(fmt);
    return `First recorded in ${fmt} · ${dateRange(p.start, p.end)}`;
  }
  const typeTiles = (gs, stats, prices = stats, instead = null) => `<div class="tiles">${gs.map(ds => { const f = ev(ds[0]).format, won = stats ? L.wins(ds) : 0, pic = ds.find(d => d.tileArt); return `<a class="tile type" href="${typeHref(ds[0].archetype, f)}"${art(pic?.tileArt)}><span>${isNew(ds) ? `<i class="debut" title="${esc(debutTitle(f))}">New</i>` : ''}<b>${esc(ds[0].archetype)}</b>${f === 'TCG' ? '' : f + ' · '}${instead ? instead(ds) : count(ds.length, 'deck')}${prices && lowest(ds) < Infinity ? ` · <span class="nowrap">from ${dollars(lowest(ds))}</span>` : ''}${won ? `<i class="won">${count(won, 'win')}</i>` : ''}</span></a>`; }).join('')}</div>`;
  /** How often deck types were played each month, darker to brighter. */
  function monthTable(caption, fmt, rows) {
    const top = Math.max(...rows.flatMap(r => r.months.map(m => m.share || 0))) || 1;
    if (!rows.length) return '';
    return `<table class="top-months"><caption>${caption}</caption><thead><tr><th scope="col">Share of ${fmt} decks</th>${rows[0].months.map(m => `<th scope="col">${monthName(m)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr><th scope="row"><a href="${typeHref(r.archetype, fmt)}">${esc(r.archetype)}</a></th>${r.months.map(m => `<td style="--heat:${((m.share || 0) / top).toFixed(2)}" title="${m.share == null ? 'Too few decks' : `${m.used} of ${count(m.total, 'deck')}`}">${m.used || m.share == null ? esc(monthShare(m)) : ''}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  }
  /** What each format plays most, side by side. */
  function formatTops(since, end) {
    const all = L.topByFormat(S.decks, ev, since, end); if (all.length < 2) return '';
    const most = Math.max(...all.map(f => f.top[0].share));
    return `<section class="format-tops" aria-labelledby="format-tops"><h2 class="sub" id="format-tops">Top decks by format</h2><div>${all.map(f => `<section><h3>${f.format}<small>${count(f.total, 'deck')}</small></h3><ol>${f.top.map(t => `<li><a href="${typeHref(t.archetype, f.format)}" style="--share:${(t.share / most * 100).toFixed(1)}%" title="${t.used} of ${count(f.total, 'deck')}"><span>${esc(t.archetype)}</span><b>${esc(percent(t.share))}</b></a></li>`).join('')}</ol></section>`).join('')}</div></section>`;
  }
  /** Most deck types have a few percent, where a move needs a decimal to show. */
  const fineShare = share => `${+(share * 100).toFixed(share < .1 ? 1 : 0)}%`;
  /** Deck types whose share of their format rose, or fell, by a point or more over 30 days. */
  function typeMoves(fmt, way) {
    const sample = L.recordedPeriod(S.decks, ev, fmt, 60), formats = fmt === 'All' ? FORMATS : [fmt];
    // The selected format supplies the end date; All shares a single end date.
    // Each format's share still uses its own recorded decks as the denominator.
    const comparisons = sample ? formats.map(f => [f, L.deckTrends(sample.decks, ev, sample.end, f, Infinity)]) : [];
    const ranked = new Map(comparisons.flatMap(([f, trend]) => (trend[way] || []).filter(r => Math.abs(r.change) >= 1)
      .map(r => [`${f}/${r.archetype}`, { before: r.beforeShare / 100, after: r.afterShare / 100, change: r.change }])));
    const { prior, recent } = comparisons[0]?.[1] || {};
    return { sample, ranked, prior, recent, enough: comparisons.some(([, trend]) => !trend.reason) };
  }
  function typeMoveWindow(moved, all) {
    if (!moved.sample) return 'No recorded decks.';
    const period = p => dateRange(p.start, p.end) + (all ? '' : ` (${count(p.total, 'deck')})`);
    return `${all ? 'Share within each format' : 'Share of decks'} · ${period(moved.prior)} → ${period(moved.recent)}`;
  }
  const researchListVisits = new Map();
  function researchListState(name) {
    const prefix = '#' + name + '/filters?';
    const linked = location.hash.startsWith(prefix) ? location.hash.slice(prefix.length) : null;
    let visit = history.state?.decklabResearchListVisit;
    if (linked !== null || visit?.name !== name || !researchListVisits.has(visit.key)) {
      visit = { name, key: `${visitPrefix}:${++visitSerial}` };
      history.replaceState({ ...history.state, decklabResearchListVisit: visit }, '', '#' + name);
    }
    const st = linked !== null ? L.readResearchListLink(name, linked) : researchListVisits.get(visit.key) || { ...S.ui[name] };
    researchListVisits.set(visit.key, st);
    S.ui[name] = st;
    return st;
  }
  function researchListShare(name, state) {
    $('#out').insertAdjacentHTML('beforebegin', '<div class="list-share" hidden><button class="btn" id="research-list-link" type="button" aria-live="polite">Copy link</button></div>');
    const link = $('#research-list-link'), row = link.parentElement;
    link.onclick = async () => {
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#${name}/filters?${L.researchListLink(name, state)}`); link.textContent = 'Copied'; }
      catch (_) { link.textContent = 'Copy failed'; }
      setTimeout(() => { link.textContent = 'Copy link'; }, 2000);
    };
    return () => { row.hidden = !L.researchListLink(name, state); };
  }
  function types() {
    const st = researchListState('types'), periods = [['30', '30 days'], ['90', '90 days'], SINCE_LIST, ['all', 'All recorded']];
    if (!periods.some(([key]) => key === st.period)) st.period = '30';
    set(filters(st, 'Archetype', 'Search decks', true));
    const months = document.createElement('div');
    $('.filters').after(months);
    let tableFormat = null;
    $('#out').insertAdjacentHTML('beforebegin', `<div class="list-head type-range-head"><p class="caption" id="type-window"></p><div class="type-range-controls"><label class="sort-pick">Period<select id="type-period">${periods.map(([key, label]) => `<option value="${key}"${key === st.period ? ' selected' : ''}>${label}</option>`).join('')}</select></label>${sortPick(st.sort, [['', 'Most played'], ['rising', 'Rising'], ['falling', 'Falling'], ['new', 'New first'], ['wins', 'Most wins'], ['price', 'Lowest price']])}</div></div>`);
    const updateShare = researchListShare('types', st);
    bind(st, function draw() {
      syncListPeriod($('#type-period'), st, '30');
      const all = st.fmt === 'All', shown = all ? st.period : st.fmt, sample = typePeriod(st.fmt, st.period);
      if (tableFormat !== shown) months.innerHTML = sample ? (all ? formatTops(sample.start, sample.end) : monthTable('Top decks by month', st.fmt, L.topByMonth(S.decks, ev, sample.end, st.fmt))) : '';
      tableFormat = shown;
      const q = L.normalize(st.q), out = $('#out'), recent = st.period === '30';
      // Rising and Falling compare two 30-day windows, so they have no period to choose.
      const moved = /^(rising|falling)$/.test(st.sort) ? typeMoves(st.fmt, st.sort) : null;
      // Do not show a separate monthly/format ranking from the hidden period.
      months.hidden = !!st.q.trim() || !!moved;
      $('#type-period').closest('label').hidden = !!moved;
      $('#type-window').textContent = moved ? typeMoveWindow(moved, all) : sample ? `${date(sample.start)} – ${date(sample.end)} · ${count(sample.decks.length, 'deck')}${recent ? ' · Estimated prices' : ''}` : 'No recorded decks.';
      // Only the recent window advertises prices; older lists may no longer be legal.
      const sort = $('#sort'), option = sort.querySelector('[value="price"]');
      option.hidden = option.disabled = !recent;
      if (!recent && st.sort === 'price') st.sort = '';
      sort.value = st.sort;
      const ds = (moved ? moved.sample?.decks : sample?.decks) || [], named = d => L.normalize(d.archetype).includes(q);
      const move = ds => moved.ranked.get(`${ev(ds[0]).format}/${ds[0].archetype}`), fits = gs => moved ? gs.filter(move) : gs;
      let gs = fits(grouped(ds.filter(named)));
      const near = q && !gs.length && !S.decks.some(named) ? fits(closeTypes(st.q, ds)) : [];
      if (near.length) gs = near;
      if (moved) gs.sort((a, b) => Math.abs(move(b).change) - Math.abs(move(a).change));
      if (st.sort === 'new') gs.sort((a, b) => isNew(b) - isNew(a));
      if (st.sort === 'wins') gs.sort((a, b) => L.wins(b) - L.wins(a)); // ties stay in most played order
      if (st.sort === 'price') gs.sort((a, b) => (lowest(a) === lowest(b) ? 0 : lowest(a) - lowest(b)));
      sort.onchange = e => { st.sort = e.target.value; st.page = 0; draw(); };
      $('#type-period').onchange = e => { st.period = e.target.value; st.page = 0; draw(); };
      st.page = Math.min(st.page, Math.max(0, Math.ceil(gs.length / 24) - 1));
      updateShare();
      out.innerHTML = (near.length ? '<p class="caption" role="status">Did you mean</p>' : '') + (gs.length ? typeTiles(gs.slice(st.page * 24, st.page * 24 + 24), !moved, !moved && recent, moved && (ds => trendLabel(move(ds), fineShare))) + pager(st, gs.length, 24) : `<p class="caption" role="status">${moved && !moved.enough ? `Not enough recent ${all ? '' : st.fmt + ' '}decks.` : moved && !moved.ranked.size ? 'No deck types moved by a point.' : 'No deck types match your filters.'}</p>`); step(out, st, draw);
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
  /** Unusual Main Deck cards that still did well, each with the list that played it. */
  function rarePicks(ds) {
    const rows = L.rarePicks(ds, nameOf); if (!rows.length) return '';
    return `<section class="card-moves rare-picks"><h3 class="sub">Rare picks that did well</h3><p class="caption">Main Deck cards in 5% of lists or fewer</p><div class="compare-grid"><div class="compare-group"><ul>${rows.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}">${esc(nameOf(r.id))}</a><span>${r.copies}x · <a href="#deck/${r.deck.id}">${esc(r.deck.placement)}<small>${esc(ev(r.deck).name)}</small></a></span></li>`).join('')}</ul></div></div></section>`;
  }
  /** Cards that go into a deck type's lists together, such as a small engine. */
  function cardSets(ds, cap) {
    const found = L.cardSets(ds, id => cap(id) > 0, nameOf); if (!found?.sets.length) return '';
    return `<section class="card-moves"><h3 class="sub">Played as a set</h3><p class="caption">Optional cards the newest ${found.lists} lists tend to add together</p><div class="compare-grid">${found.sets.map(s => `<div class="compare-group"><h4>${Math.round(s.used / found.lists * 100)}% of lists</h4><ul>${s.cards.map(c => `<li><a href="#card/${c.id}" data-card="${c.id}" data-img="${c.id}">${esc(nameOf(c.id))}</a><span>${c.typical}x</span></li>`).join('')}</ul></div>`).join('')}</div></section>`;
  }
  const typesIn = fmt => new Map(grouped(S.decks.filter(d => ev(d).format === fmt)).map(ds => [ds[0].archetype, ds]));
  const keysFor = new Map(); // format -> each deck type's key cards
  const keysIn = (fmt, types) => { if (!keysFor.has(fmt)) keysFor.set(fmt, new Map([...types].map(([a, ds]) => [a, L.keyCards(ds)]).filter(([, cards]) => cards))); return keysFor.get(fmt); };
  const compareHref = (fmt, a, b, period = 'all') => `#compare/${L.compareTypeLink(fmt, a, b, period)}`;
  /** The most similar deck type, or else the most played one, to compare this one with. */
  function rival(fmt, name) {
    const keys = keysIn(fmt, typesIn(fmt)); if (!keys.has(name)) return null;
    return L.similarDecks(keys, name, { limit: 1 })[0]?.name ?? [...keys.keys()].find(other => other !== name) ?? null;
  }
  /** Two deck types side by side. */
  function compare() {
    // Read the raw fragment before decoding the two names so slashes, pipes and
    // question marks in names cannot be mistaken for link syntax.
    const link = L.readCompareTypeLink(location.hash.slice('#compare/'.length));
    if (!link || !FORMATS.includes(link.format)) return missing('Nothing to compare', 'types', 'Deck Types');
    const { format: fmt, names } = link, types = typesIn(fmt), keys = keysIn(fmt, types);
    if (names[0] === names[1] || !names.every(n => keys.has(n))) return missing('Nothing to compare', 'types', 'Deck Types');
    const periods = [['all', 'All recorded'], ['30', '30 days'], ['90', '90 days'], ...(listStart(fmt) ? [SINCE_LIST] : [])];
    const period = periods.some(([key]) => key === link.period) ? link.period : 'all';
    const canonical = compareHref(fmt, ...names, period);
    if (location.hash !== canonical) history.replaceState(history.state, '', canonical);
    const sample = typePeriod(fmt, period), recent = typePeriod(fmt, '30');
    if (!sample || !recent) return missing('Nothing to compare', 'types', 'Deck Types');
    const sides = names.map(n => sample.decks.filter(d => d.archetype === n)), full = sides.map(ds => L.fullTypeLists(ds).length);
    const cards = L.compareTypes(...sides, nameOf);
    // Prices only describe the latest 30-day recorded window, as before. Never
    // present them as estimates for an older selected research period.
    const cheapest = names.map(n => lowest(recent.decks.filter(d => d.archetype === n)));
    const months = names.map(n => ({ archetype: n, months: L.useByMonth(S.decks, ev, recent.end, fmt, d => d.archetype === n) }));
    const pct = n => n > 0 && n < .005 ? '<1%' : n < 1 ? `${Math.min(99, Math.round(n * 100))}%` : '100%';
    const choices = [...keys.keys()].sort((a, b) => a.localeCompare(b));
    const pick = side => `<span class="versus-pick"><b aria-hidden="true">${esc(names[side])}</b><select data-side="${side}" aria-label="${side ? 'Second' : 'First'} deck type">${choices.filter(n => n !== names[1 - side]).map(n => `<option${n === names[side] ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></span>`;
    const row = (label, cells) => cells.every(c => c === '–') ? '' : `<tr><th scope="row">${label}</th>${cells.map(c => `<td>${c}</td>`).join('')}</tr>`;
    const group = (title, list) => list.length ? `<h3 class="sub">${title} <span class="caption">${list.length}</span></h3><div class="ygo-grid">${list.map(r => {
      const counts = [r.a, r.b].map((share, i) => `${names[i]}: ${Math.round(share * full[i])} of ${count(full[i], 'full list')}`).join(' · ');
      return item(r.id, fmt, '', `<span class="usage-label" role="img" aria-label="${esc(counts)}" title="${esc(counts)}">${esc(pct(r.a))} · ${esc(pct(r.b))}</span>`);
    }).join('')}</div>` : '';
    const keyResults = !cards ? '<p class="caption" role="status">Key cards need at least 5 full lists on each side.</p>' : !cards.onlyA.length && !cards.onlyB.length && !cards.both.length ? '<p class="caption" role="status">No key cards in this period.</p>' : `<p class="caption">Key cards: at least half of 40–60 card Main Deck lists (Main + Extra). Shares: ${esc(names[0])} · ${esc(names[1])}</p>${group(`Key only in ${esc(names[0])}`, cards.onlyA)}${group(`Key only in ${esc(names[1])}`, cards.onlyB)}${group('Key in both', cards.both)}`;
    set(`<div class="type-top"><a class="btn back" href="${typeHref(names[0], fmt)}">← Back</a></div><h2 class="sub">Compare decks</h2>
      <div class="list-head type-range-head compare-period"><p class="caption" id="compare-window" role="status">${fmt} · ${date(sample.start)} – ${date(sample.end)}</p><label class="sort-pick">Period<select id="compare-period">${periods.map(([key, label]) => `<option value="${key}"${key === period ? ' selected' : ''}>${label}</option>`).join('')}</select></label></div>
      <table class="versus"><thead><tr><td></td><th scope="col">${pick(0)}</th><th scope="col">${pick(1)}</th></tr></thead><tbody>${row('Recorded decks', sides.map(ds => ds.length))}${row('Wins', sides.map(L.wins))}${row('Full lists', full)}${period === 'all' || period === '30' ? row('Est. price from · 30 days', cheapest.map(p => p < Infinity ? dollars(p) : '–')) : ''}</tbody></table>
      ${monthTable('Share by month · latest six months', fmt, months)}${keyResults}`);
    $('#compare-period').onchange = e => { history.replaceState(history.state, '', compareHref(fmt, ...names, e.target.value)); route(); $('#compare-period').focus(); };
    view.querySelectorAll('[data-side]').forEach(s => s.onchange = () => { const next = [...names]; next[+s.dataset.side] = s.value; history.replaceState(history.state, '', compareHref(fmt, ...next, period)); route(); $(`[data-side="${s.dataset.side}"]`)?.focus(); });
  }
  function similarTiles(fmt, name) {
    const types = typesIn(fmt); keysIn(fmt, types);
    const rows = L.similarDecks(keysFor.get(fmt), name);
    return rows.length ? `<section id="similar"><h3 class="sub">Similar decks</h3><div class="tiles">${rows.map(r => `<a class="tile" href="${typeHref(r.name, fmt)}"${art(types.get(r.name).find(d => d.tileArt)?.tileArt)}><span><b>${esc(r.name)}</b>Shares ${r.shared} of its ${r.of} key cards</span></a>`).join('')}</div></section>` : '';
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
  // Ordinary links keep the last view of a deck type, while Back and Forward
  // restore the filters of that individual visit.
  const typeLast = new Map(), typeVisits = new Map();
  /** A recorded deck against the saved list and catalog. Null if the deck or list cannot be checked. */
  const checks = new WeakMap();
  function today(d) {
    if (!checks.has(d)) {
      const fmt = ev(d).format, known = S.formatLimits?.[fmt] && L.formatYdk(d.rawParts, S.byId, S.aliases).text;
      checks.set(d, known ? L.deckProblems(d, S.byId, id => statusValue(S.byId.get(id), fmt), fmt) : null);
    }
    return checks.get(d);
  }
  /** The same deck type with no known/unchecked violations and the fewest card differences. */
  function closestLegal(d) {
    if (d.archetype === 'Unknown' || !today(d)?.problems.length) return;
    const legal = decksOf(`${ev(d).format}/${d.archetype}`).filter(x => { const r = today(x); return r && !r.problems.length && !r.unsure.length; });
    return L.closestLists(d, legal, ev, x => !!today(x), 1)[0];
  }
  function savedListLabel(fmt) {
    const effective = S.formatLists?.formats?.[fmt]?.effective;
    const parsed = typeof effective === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(effective) ? new Date(effective + 'T00:00:00Z') : null;
    const verified = parsed && Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === effective;
    return `Saved ${fmt} list · ${verified ? date(effective) : 'Date unverified'}`;
  }
  function legalLine(d) {
    const fmt = ev(d).format, r = today(d); if (!r) return '';
    const list = savedListLabel(fmt) + (r.unsure.length ? ' · ' + count(r.unsure.length, 'card') + ' unchecked' : ''), bad = r.problems.map(p => p.id ? `<a href="#card/${p.id}" data-card="${p.id}" data-img="${p.id}">${esc(nameOf(p.id))}</a> ${esc(p.text)}` : esc(p.text));
    const more = bad.length > 4 ? `<details><summary>${bad.length - 3} more</summary><ul>${bad.slice(3).map(x => `<li>${x}</li>`).join('')}</ul></details>` : '', shown = more ? bad.slice(0, 3) : bad;
    const state = bad.length ? ['no', 'Fails saved checks'] : r.unsure.length ? ['maybe', 'Incomplete check'] : ['yes', 'Passes saved checks'];
    return `<div class="deck-legal ${state[0]}"><p><b>${state[1]}</b><small>${esc(list)}</small></p>${bad.length ? `<ul>${shown.map(x => `<li>${x}</li>`).join('')}</ul>${more}` : ''}</div>`;
  }
  function type(arg) {
    // Read the encoded name and filters separately; names may contain slashes.
    const linked = location.hash.match(/^#type\/(TCG|OCG|Genesys)\/([^/]+)\/filters\?(.*)$/);
    if (linked) {
      try { arg = linked[1] + '/' + decodeURIComponent(linked[2]); }
      catch (_) { return missing('Deck type not found', 'types', 'Deck Types'); }
    }
    const i = arg.indexOf('/'), fmt = arg.slice(0, i), name = arg.slice(i + 1);
    const ds = decksOf(arg);
    if (!ds.length) return missing('Deck type not found', 'types', 'Deck Types');
    const cap = id => { const c = S.byId.get(id), n = statusValue(c, fmt); if (fmt === 'Genesys') return !c || n == null || /Link|Pendulum|Token/.test(c.type) ? 0 : 3; return n ?? 3; };
    const s = L.sampleDeck(ds, cap, nameOf), title = esc(name) + (fmt === 'TCG' ? '' : ' · ' + fmt);
    const illegal = new Set(ds.filter(d => today(d)?.problems.length)), canHide = illegal.size && illegal.size < ds.length;
    const periods = [['all', 'All recorded'], ['30', '30 days'], ['90', '90 days'], ...(listStart(fmt) ? [SINCE_LIST] : [])];
    const first = ev(ds[ds.length - 1]).date;
    // Older lists can hold cards that are banned now, so only this month's are ranked by price.
    const recent = typePeriod(fmt, '30'), priceSince = recent.start, cheap = ds.filter(d => ev(d).date >= priceSince && ev(d).date <= recent.end && deckPrice(d) != null).sort((a, b) => deckPrice(a) - deckPrice(b));
    const best = [...ds].sort((a, b) => rank(a.placement) - rank(b.placement));
    const use = L.cardShares(ds, s, cap, nameOf), other = rival(fmt, name), cost = L.typicalCost({ main: s?.main, extra: s?.extra }, S.byId);
    let visit = history.state?.decklabTypeVisit;
    if (linked || visit?.type !== arg || typeof visit.key !== 'string') {
      visit = { type: arg, key: `${visitPrefix}:${++visitSerial}` };
      history.replaceState({ ...history.state, decklabTypeVisit: visit }, '', linked ? typeHref(name, fmt) : location.href);
    }
    const defaults = { page: 0, sort: ['wins', 'price'].includes(S.ui.types.sort) ? S.ui.types.sort : '', q: '', period: 'all', legal: false, view: 'cards', finish: '' };
    const state = linked ? L.readTypeResearchLink(linked[3], {
      view: ['cards', ...(use ? ['copies', 'searches', ...(cost.total ? ['price'] : [])] : [])],
      period: periods.map(([key]) => key), sort: ds.length > 1 ? ['', 'wins', ...(cheap.length ? ['price'] : [])] : [''],
      finish: L.finishCounts(ds).map(([f]) => f), query: ds.length > 1, legal: canHide,
    }) : typeVisits.get(visit.key) || { ...(typeLast.get(arg) || defaults) };
    if (!periods.some(([key]) => state.period === key)) state.period = 'all';
    if (!cheap.length && state.sort === 'price') state.sort = '';
    typeVisits.set(visit.key, state); typeLast.set(arg, state);
    const sec = (label, m, key) => m.size ? `<div class="sample-section"><div class="sample-label">${label}<span>${L.size(m)} cards</span></div>${key === 'main' ? mixBar(m) : ''}${deckGrid(m, fmt, null, use?.shares[key])}</div>` : '';
    const more = (label, cards) => cards?.length ? `<div class="sample-section"><div class="sample-label">${label}</div>${deckGrid(cards.map(c => [c.id, c.typical]), fmt, null, new Map(cards.map(c => [c.id, c.usage])))}</div>` : '';
    const split = (label, cards) => cards.length ? `<div class="sample-section"><h3 class="sample-label">${label}</h3><ul class="copy-rows">${cards.map(([id, parts]) => {
      const pct = n => n < .01 ? '<1%' : `${n < 1 ? Math.min(99, Math.round(n * 100)) : 100}%`;
      const shown = [...parts.map((share, i) => [i + 1, share]).reverse(), [0, 1 - parts.reduce((a, b) => a + b, 0)]].filter(([, share]) => share > .001), words = shown.map(([n, share]) => `${n ? `${n}×` : 'None'} ${pct(share)}`);
      // Narrow parts keep their color but no text.
      return `<li><a href="#card/${id}" data-card="${id}" data-img="${id}">${esc(nameOf(id))}</a><span class="copy-bar" role="img" aria-label="${esc(words.join(', '))}">${shown.map(([n, share], i) => `<span class="c${n}${share < .17 ? ' tight' : share < .4 ? ' snug' : ''}" style="--w:${share}" title="${esc(words[i])}">${esc(words[i])}</span>`).join('')}</span></li>`;
    }).join('')}</ul></div>` : '';
    /** Each card that adds others in this deck from the Deck to the hand. Card text loads the first time. */
    const showSearches = () => finder().then(f => {
      const ids = [...s.main.keys(), ...s.extra.keys(), ...use.others.map(c => c.id)], place = new Map(ids.map((id, i) => [id, i]));
      return L.deckSearches(f, ids).map(r => ({ ...r, adds: r.adds.sort((a, b) => place.get(a) - place.get(b)) }));
    }).then(rows => rows.length ? `<ul class="search-rows">${rows.map(r => `<li>${item(r.id, fmt, '')}<div class="ygo-grid" role="group" aria-label="${esc(nameOf(r.id))} can add">${r.adds.map(id => item(id, fmt, '')).join('')}</div></li>`).join('')}</ul>` : '<p class="caption" role="status">No searches found in this deck’s card text.</p>', () => '<p class="caption" role="status">Card text could not be loaded.</p>')
      .then(html => { const box = $('#searches'); if (box && location.hash === shownAt) box.innerHTML = html; });
    const shownAt = location.hash;
    /** What the typical list costs, and where the money goes. */
    const priceView = () => `<div class="price-pair"><p><b>${dollars(cost.total)}</b>Typical list</p>${cheap.length ? `<a href="#deck/${cheap[0].id}"><b>${dollars(deckPrice(cheap[0]))}</b>Cheapest this month →</a>` : ''}</div>
      <ol class="event-types cost-rows">${cost.top.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}"><span>${r.copies}× ${esc(nameOf(r.id))}</span><i style="--n:${r.cost / cost.top[0].cost}"></i><b>${money(r.cost)}</b></a></li>`).join('')}</ol>
      <p class="caption">${cost.rest.copies ? `The other ${count(cost.rest.copies, 'card')}: ${money(cost.rest.cost)}. ` : ''}${cost.unpriced ? `No price for ${count(cost.unpriced, 'card')}. ` : ''}Estimates in USD. The typical list has no Side Deck.</p>`;
    const listView = () => {
      if (use && state.view === 'price' && cost.total) return priceView();
      if (use && state.view === 'searches') return '<div class="sample-bar"><p class="caption">What each card can add from the Deck to your hand. Some may be missing.</p></div><div id="searches"><p class="caption" role="status">Loading…</p></div>';
      if (!use || state.view !== 'copies') return `<div class="sample-bar"><p class="caption">${use ? `% of ${s.lists} recorded lists that play each card` : `Common cards across ${count(s.lists, 'recorded list')}`}</p></div>${sec('Main Deck', s.main, 'main')}${sec('Extra Deck', s.extra, 'extra')}${more('Also played', use?.others)}${more('Side Deck picks', use?.side)}`;
      const rows = (ids, ...keys) => ids.map(id => [id, use.copies[keys.find(k => use.copies[k].has(id))].get(id)]);
      return `<div class="sample-bar"><p class="caption">Copies in ${s.lists} recorded lists</p></div>${split('Main Deck', rows([...s.main.keys()], 'main'))}${split('Extra Deck', rows([...s.extra.keys()], 'extra'))}${split('Also played', rows(use.others.map(c => c.id), 'main', 'extra'))}${split('Side Deck picks', rows(use.side.map(c => c.id), 'side'))}`;
    };
    set(`<div class="type-top"><a class="btn back" href="#types">← Decks</a><span>${other ? `<a class="btn" href="${compareHref(fmt, name, other)}">Compare</a> ` : ''}<button class="btn" id="follow" aria-live="polite"></button></span></div>${s ? `<section class="sample-deck"><div class="sample-top"><h2>${title}</h2><div class="sample-info">Avg. main · ${Math.floor(s.average + .5)}</div></div>${use ? `<div class="seg sample-view" role="group" aria-label="Show">${[['cards', 'Cards'], ['copies', 'Copies'], ['searches', 'Searches'], ...(cost.total ? [['price', 'Price']] : [])].map(([key, label]) => `<button data-view="${key}" aria-pressed="${key === state.view}">${label}</button>`).join('')}</div>` : ''}<div id="sample-list">${listView()}</div></section>` : `<h2 class="sub">${title}</h2>`}${cardSets(ds, cap)}${cardMoves(ds)}${rarePicks(ds)}${monthBars(fmt, d => d.archetype === name)}${similarTiles(fmt, name)}<h3 class="sub">Tournament decks</h3><div class="list-head type-range-head"><p class="caption" id="type-result-window" role="status"></p><div class="type-range-controls"><label class="sort-pick">Period<select id="type-result-period">${periods.map(([key, label]) => `<option value="${key}"${key === state.period ? ' selected' : ''}>${label}</option>`).join('')}</select></label>${ds.length > 1 ? sortPick(state.sort, [['', 'Newest'], ['wins', 'Best finish'], ...(cheap.length ? [['price', 'Lowest price']] : [])]) : ''}</div></div><div class="finishes" id="type-finishes" role="group" aria-label="Finish"></div>${ds.length > 1 ? `<label class="field event-find"><input type="search" id="type-find" aria-label="Find a tournament deck" placeholder="Player, event or card" value="${esc(state.q)}" maxlength="128" autocomplete="off" aria-describedby="multi-search-hint"><small id="multi-search-hint" class="caption">Join terms: Ash + Droll</small></label>` : ''}<div class="event-result-status">${ds.length > 1 ? '<p class="caption" id="type-matches" role="status"></p>' : '<span></span>'}<button class="btn" id="type-link" type="button" aria-live="polite" hidden>Copy link</button></div>${canHide ? `<label class="legal-pick"><input type="checkbox" id="type-legal"${state.legal ? ' checked' : ''} aria-label="Hide known violations" aria-describedby="type-legal-snapshot"> <span>Hide known violations <small class="caption" id="type-legal-snapshot">· ${esc(savedListLabel(fmt))}</small></span></label>` : ''}<div id="out"></div>`);
    followButton(arg, ds);
    const link = $('#type-link'), linkQuery = () => L.typeResearchLink(state);
    const syncLink = () => { link.hidden = !linkQuery(); };
    link.onclick = async () => {
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}${typeHref(name, fmt)}/filters?${linkQuery()}`); link.textContent = 'Copied'; }
      catch (_) { link.textContent = 'Copy failed'; }
      setTimeout(() => { link.textContent = 'Copy link'; }, 2000);
    };
    for (const b of document.querySelectorAll('.sample-view button')) b.onclick = () => {
      state.view = b.dataset.view; hidePeek(); $('#sample-list').innerHTML = listView();
      for (const x of document.querySelectorAll('.sample-view button')) x.setAttribute('aria-pressed', x === b);
      syncLink();
      if (state.view === 'searches') showSearches();
    };
    const draw = () => {
      const sample = typePeriod(fmt, state.period), since = state.period === 'all' ? first : sample.start;
      const byPrice = cheap.length && state.sort === 'price';
      const every = (byPrice ? cheap : state.sort === 'wins' ? best : ds).filter(d => ev(d).date >= since && ev(d).date <= sample.end && !(state.legal && illegal.has(d)));
      const finishes = L.finishCounts(every);
      if (finishes.length < 2 || !finishes.some(([f]) => f === state.finish)) state.finish = '';
      $('#type-finishes').innerHTML = finishes.length > 1 ? finishes.map(([f, n]) => `<button data-finish="${f}" aria-pressed="${f === state.finish}">${f} <b>${n}</b></button>`).join('') : '';
      const base = state.finish ? every.filter(d => L.finishOf(d.placement) === state.finish) : every;
      const from = byPrice && priceSince > since ? priceSince : since;
      $('#type-result-window').textContent = `${count(base.length, 'deck')} · ${date(from)} – ${date(sample.end)}${byPrice ? ' · Estimated prices' : ''}`;
      const q = L.normalize(state.q), list = q ? base.filter(L.deckSearchMatcher(state.q, S.byId, S.aliases)) : base;
      const matches = $('#type-matches');
      if (matches) matches.textContent = q ? list.length ? `${list.length} of ${base.length} decks` : 'No matching decks.' : '';
      state.page = Math.min(state.page, Math.max(0, Math.ceil(list.length / 12) - 1));
      $('#out').innerHTML = (byPrice ? `<p class="caption">Estimated, Side Deck included</p>` : '') + `<div class="tiles">${list.slice(state.page * 12, state.page * 12 + 12).map(d => `<a class="tile" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${byPrice ? `${dollars(deckPrice(d))} · ` : ''}${esc(d.player || 'Unknown player')}</b>${esc(d.placement || '')}${d.placement ? ' · ' : ''}${esc(ev(d).name)}<br>${date(ev(d).date)}</span></a>`).join('')}</div>` + pager(state, list.length, 12) + (!base.length ? `<p class="caption">No ${state.legal ? 'matching ' : ''}decks in this period.</p>` : '');
      syncLink(); step($('#out'), state, draw);
    };
    $('#type-finishes').onclick = e => {
      const f = e.target.closest('[data-finish]')?.dataset.finish; if (!f) return;
      state.finish = f === state.finish ? '' : f; state.page = 0; hidePeek(); draw(); $(`[data-finish="${f}"]`).focus();
    };
    $('#type-result-period').onchange = e => { state.period = e.target.value; state.page = 0; draw(); };
    if ($('#sort')) $('#sort').onchange = e => { state.sort = e.target.value; state.page = 0; draw(); };
    if ($('#type-legal')) $('#type-legal').onchange = e => { state.legal = e.target.checked; state.page = 0; draw(); };
    if ($('#type-find')) $('#type-find').oninput = e => { state.q = e.target.value; state.page = 0; hidePeek(); draw(); };
    draw();
    if (use && state.view === 'searches') return showSearches();
  }
  function downloadText(text, filename, type = 'application/octet-stream') {
    // Safari can append .txt to text/plain downloads despite the .ydk filename.
    // Generic binary MIME preserves the requested extension; bytes remain YDK text.
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([text], { type }));
    a.href = url; a.download = filename;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function deck(id) {
    const d = S.decks.find(x => x.id === +id); if (!d) return missing('Deck not found', 'types', 'Deck Types');
    const e = ev(d), all = [d.main, d.extra, d.side].flatMap(m => [...m]); let total = 0, priced = 0, copies = 0, points = 0, partial = false;
    for (const [i, n] of all) { const c = S.byId.get(i); copies += n; if (c?.price != null) { total += c.price * n; priced += n; } const p = statusValue(c, 'Genesys'); if (p != null) points += p * n; else partial = true; }
    const ydk = L.formatYdk(d.rawParts, S.byId, S.aliases);
    const sections = [['main', d.main], ['extra', d.extra], ['side', d.side]].filter(([, cards]) => cards.size);
    const pill = (k, v) => v ? `<span><b>${k}:</b> ${esc(v)}</span>` : '';
    const sec = (key, m) => `<section class="deck-section"><h3 id="deck-section-${key}" class="section-heading deck-section-target" tabindex="-1">${sectionName(key)} Deck · ${L.size(m)} cards</h3>${m === d.main ? mixBar(m) : ''}${deckGrid(m, e.format, d.images)}</section>`;
    const jumps = sections.length > 1 ? `<div class="deck-jumps" role="group" aria-label="Jump to deck section">${sections.map(([key, cards]) => `<button class="btn" type="button" data-deck-jump="${key}" aria-controls="deck-section-${key}" aria-label="Jump to ${sectionName(key)} Deck, ${L.size(cards)} cards">${sectionName(key)} <b>${L.size(cards)}</b></button>`).join('')}</div>` : '';
    const returnHash = history.state?.decklabDeckReturn;
    const returnRoute = typeof returnHash === 'string' ? returnHash.slice(1).split('/')[0] : '';
    const backLabels = { home: 'Home', types: 'Decks', type: 'Deck type', events: 'Events', event: 'Tournament', deck: 'Previous deck', card: 'Card' };
    const knownReturn = typeof returnHash === 'string' && returnHash.startsWith('#') && Object.hasOwn(backLabels, returnRoute);
    const tournament = eventDecks(d.event), selected = history.state?.decklabEventDeckIds;
    const selectedIds = new Set(Array.isArray(selected) ? selected : []);
    const matching = tournament.filter(x => selectedIds.has(x.id));
    // Only the visible result cohort from this history entry can narrow the arrows.
    const filtered = matching.length < tournament.length && matching.length === selectedIds.size && matching.includes(d);
    // A card's list search may span many events. Keep its exact ordered
    // result set on this deck visit, not on unrelated event/direct visits.
    const cardOrder = history.state?.decklabCardListOrder;
    const byDeckId = cardOrder?.version === version && Array.isArray(cardOrder.ids)
      ? new Map(S.decks.map(x => [x.id, x])) : null;
    const cardField = byDeckId && cardOrder.ids.map(id => byDeckId.get(id));
    const fromCard = !!(cardField && cardField.includes(d) && cardField.every(Boolean) &&
      new Set(cardField).size === cardField.length);
    const field = fromCard ? cardField : filtered ? matching : tournament, at = field.indexOf(d);
    const scoped = fromCard || filtered;
    const stepLabel = fromCard ? 'Matching tournament lists' : filtered ? 'Matching decks at this event' : 'Decks at this event';
    const step = (way, sign, label) => { const x = field[at + way]; return `<button class="btn" data-step="${way}" aria-label="${label} deck${x ? `: ${esc([x.placement, x.player || 'Unknown player', x.archetype].filter(Boolean).join(', '))}` : ''}"${x ? '' : ' disabled'}>${sign}</button>`; };
    set(`<div class="type-top"><a class="btn back" href="${esc(knownReturn ? returnHash : '#event/' + d.event)}">← ${knownReturn ? backLabels[returnRoute] : 'Tournament'}</a>${field.length > 1 ? `<div class="deck-steps" role="group" aria-label="${stepLabel}">${step(-1, '←', 'Previous')}<span>${at + 1} of ${field.length}${scoped ? ' matches' : '<i> at this event</i>'}</span>${step(1, '→', 'Next')}</div>` : scoped ? '<span class="caption">1 match</span>' : ''}</div><div class="deck-header"${art(d.headArt)}><h2>${esc(d.player || 'Unknown player')} — ${esc(d.archetype)} · ${e.format}</h2>
      <div class="deck-meta">${pill('Event', e.name)}${pill('Date', date(e.date))}${pill('Placement', d.placement)}${e.format === 'Genesys' ? pill('Genesys points', points + (partial ? ' (partial)' : '')) : ''}${pill('Catalog estimate (USD)', priced ? money(total) + (priced < copies ? ' (partial)' : '') : 'Unavailable')}</div>${legalLine(d)}${jumps}
      <div class="links"><a class="btn" href="${typeHref(d.archetype, e.format)}">Similar decks</a>${d.url ? `<a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">YGOPRODeck ↗</a>` : ''}<button class="btn" id="copy">Copy decklist</button><button class="btn" id="ydk"${ydk.text ? '' : ' disabled aria-describedby="ydk-note"'}>Download .ydk</button><button class="btn" id="print">Print list</button></div>${ydk.text ? '' : '<p class="caption" id="ydk-note">Download unavailable: ' + esc(ydk.reason) + '.</p>'}</div>${sections.map(([key, cards]) => sec(key, cards)).join('')}`);
    // These are in-page jumps, not route or history changes. Focus the heading
    // so keyboard and touch users reach the same recorded section.
    for (const button of document.querySelectorAll('[data-deck-jump]')) button.onclick = () => {
      const heading = document.getElementById(button.getAttribute('aria-controls'));
      if (!heading) return;
      heading.focus({ preventScroll: true });
      heading.scrollIntoView({ block: 'start' });
    };
    if (knownReturn) $('.back').onclick = event => { event.preventDefault(); history.back(); };
    for (const b of document.querySelectorAll('.deck-steps button')) b.onclick = () => {
      // Takes this deck's place in the history, so Back still leaves the tournament's decks in one press.
      const { decklabCostsOpen, decklabLegalOpen, decklabClosest, decklabPeerCompareOpen, decklabScrollVisit, ...kept } = history.state || {}, hash = '#deck/' + field[at + +b.dataset.step].id;
      history.replaceState(kept, '', hash); route(true, true);
      ($(`.deck-steps [data-step="${b.dataset.step}"]:not(:disabled)`) || $('.deck-steps button:not(:disabled)')).focus({ preventScroll: true });
    };
    paper = { deck: d, title: d.archetype === 'Unknown' ? d.player || 'Deck list' : d.archetype, details: [d.player, d.placement, e.name, date(e.date), e.format].filter(Boolean).join(' · ') };
    $('#print').onclick = () => print();
    const costs = L.priciestCards(d, S.byId);
    if (costs.length > 1) $('.deck-header').insertAdjacentHTML('afterend', `<details class="data-details deck-costs"><summary>Most expensive cards</summary><ol class="event-types">${costs.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}"><span>${r.copies}× ${esc(nameOf(r.id))}</span><i style="--n:${r.cost / costs[0].cost}"></i><b>${money(r.cost)}</b></a></li>`).join('')}</ol><p class="caption">${Math.round(costs.reduce((sum, r) => sum + r.share, 0) * 100)}% of the estimate</p></details>`);
    // Keep an open panel on this history entry, not on every deck.
    const keepOpen = (panel, key) => {
      panel.open = history.state?.[key] === true;
      panel.addEventListener('toggle', () => {
        if (panel.isConnected && history.state?.[key] !== panel.open)
          history.replaceState({ ...history.state, [key]: panel.open }, '');
      });
    };
    if ($('.deck-costs')) keepOpen($('.deck-costs'), 'decklabCostsOpen');
    const changes = (title, diff, side) => {
      const rows = diff.flatMap(part => [...part[side]].map(([id, n]) => ({ id, n, section: part.section })));
      return `<div class="compare-group"><h3>${title}</h3>${rows.length ? `<ul>${rows.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}">${esc(nameOf(r.id))}<small>${sectionName(r.section)} Deck</small></a><span>${r.n}×</span></li>`).join('')}</ul>` : '<p class="caption">Nothing</p>'}</div>`;
    };
    const finish = x => [x.placement, ev(x).name, date(ev(x).date)].filter(Boolean).join(' · ');
    const closest = document.createElement('details');
    closest.className = 'data-details closest-lists';
    closest.innerHTML = '<summary>Closest lists</summary><div></div>';
    if (L.size(d.main) >= 40) $('.deck-header').after(closest);
    const closestHash = location.hash, savedClosest = history.state?.decklabClosest;
    const openRows = Array.isArray(savedClosest?.rows) ? savedClosest.rows : [];
    let peerId = Number.isSafeInteger(savedClosest?.peer) ? savedClosest.peer : 0;
    const drawClosest = () => {
      const box = closest.lastElementChild; if (!closest.open || box.childElementCount) return;
      const verified = x => x === d ? !!ydk.text : !!L.formatYdk(x.rawParts, S.byId, S.aliases).text;
      if (!L.completeRecordedDeck(d, verified)) {
        peerId = 0;
        box.innerHTML = '<p class="caption">A complete, verified list is needed.</p>'; return;
      }
      // Offer only other complete records at this actual event. The global
      // nearest-list ranking below stays independent of this optional choice.
      const peers = tournament.filter(x => x.id !== d.id && L.completeRecordedDeck(x, verified));
      if (!peers.some(x => x.id === peerId)) peerId = 0;
      const picker = peers.length ? `<label class="field event-peer-pick">Compare event result<select id="event-peer-select"><option value="0">Choose a recorded list</option>${peers.map(x => `<option value="${x.id}"${x.id === peerId ? ' selected' : ''}>${esc([x.placement, x.player || 'Unknown player', x.archetype].filter(Boolean).join(' · '))}</option>`).join('')}</select></label><div id="event-peer-diff" hidden></div>` : '';
      const nearest = L.closestLists(d, S.decks, ev, verified).map(({ deck: x, diff, changed }) => {
        const who = x.player || 'Unknown player', where = [x.archetype === d.archetype ? '' : x.archetype, finish(x)].filter(Boolean).join(' · ');
        return `<details data-closest-id="${x.id}"${openRows.includes(x.id) ? ' open' : ''}><summary><span><b>${esc(who)}</b><small>${esc(where)}</small></span><i>${changed ? `${changed} changed` : 'Same list'}</i></summary>${changed ? `<div class="compare-grid">${changes('Only in this deck', diff, 'mine')}${changes('Only in the other', diff, 'theirs')}</div>` : ''}<a class="btn" href="#deck/${x.id}">Open list</a></details>`;
      }).join('') || '<p class="caption">No other verified lists in this format.</p>';
      box.innerHTML = picker + nearest;
      const select = box.querySelector('#event-peer-select'), result = box.querySelector('#event-peer-diff');
      if (!select) return;
      const drawPeer = () => {
        const peer = peers.find(x => x.id === peerId);
        result.hidden = !peer;
        if (!peer) { result.innerHTML = ''; return; }
        const diff = L.sectionDiff(d, peer), sum = side => diff.reduce((n, part) => n + L.size(part[side]), 0);
        const changed = Math.max(sum('mine'), sum('theirs'));
        result.innerHTML = `<p class="caption" role="status"><b>${esc(peer.archetype)}</b> · ${esc(peer.player || 'Unknown player')} · ${changed ? changed + ' changed' : 'Same list'}</p>${changed ? `<div class="compare-grid">${changes('Only in this deck', diff, 'mine')}${changes('Only in the other', diff, 'theirs')}</div>` : ''}<a class="btn" href="#deck/${peer.id}">Open list</a>`;
      };
      select.onchange = () => {
        peerId = peers.find(x => x.id === +select.value)?.id || 0;
        drawPeer(); saveClosest();
      };
      drawPeer();
    };
    const saveClosest = () => {
      if (!closest.isConnected || location.hash !== closestHash) return;
      const rows = closest.lastElementChild.childElementCount
        ? [...closest.querySelectorAll('[data-closest-id][open]')].map(row => +row.dataset.closestId)
        : openRows;
      const next = { open: closest.open, rows, peer: peerId };
      if (JSON.stringify(history.state?.decklabClosest) !== JSON.stringify(next))
        history.replaceState({ ...history.state, decklabClosest: next }, '');
    };
    closest.addEventListener('toggle', () => { drawClosest(); saveClosest(); }, true);
    // Save the actual expanded rows before a link can move to a new history entry.
    closest.addEventListener('click', event => { if (event.target.closest('a[href^="#"]')) saveClosest(); });
    closest.open = savedClosest?.open === true;
    drawClosest(); // Restore height before route() restores scrolling.
    const compare = document.createElement('details');
    compare.className = 'data-details deck-compare';
    compare.innerHTML = '<summary>Compare with its deck type</summary><div id="peer-compare"></div>';
    $('.deck-header').after(compare);
    if (ydk.text) $('.deck-header').after(handPanel(d.main, e.format, d.images));
    const legal = closestLegal(d);
    if (legal) {
      $('.deck-header').insertAdjacentHTML('afterend', `<details class="data-details legal-list"><summary>Closest list passing saved checks</summary><p class="caption"><b>${esc(legal.deck.player || 'Unknown player')}</b> · ${esc(finish(legal.deck))}</p><div class="compare-grid">${changes('Only in this list', legal.diff, 'mine')}${changes('Only in recorded alternative', legal.diff, 'theirs')}</div><a class="btn" href="#deck/${legal.deck.id}">Open recorded list</a></details>`);
      keepOpen($('.legal-list'), 'decklabLegalOpen');
    }
    const drawPeerComparison = () => {
      if (!compare.open || compare.dataset.ready) return;
      compare.dataset.ready = 'true';
      const result = L.compareDecks(d, S.decks, ev, x => !!L.formatYdk(x.rawParts, S.byId, S.aliases).text, nameOf);
      const box = compare.querySelector('#peer-compare');
      if (result.reason) { box.innerHTML = '<p class="caption">' + esc(result.reason) + '</p>'; return; }
      const sectionLabel = {main: 'Main', extra: 'Extra', side: 'Side'};
      const rows = (title, items, empty, own) => `<div class="compare-group"><h3>${title}</h3>${items.length ? '<ul>' + items.map(r => `<li><a href="#card/${r.id}" data-card="${r.id}" data-img="${r.id}">${esc(nameOf(r.id))}<small>${sectionLabel[r.section]}${own ? ' · ' + r.copies + (r.copies === 1 ? ' copy' : ' copies') + ' here' : ''}</small></a><span><b>${r.lists}/${result.count} · ${Math.round(r.lists * 100 / result.count)}%</b>${r.typical ? '<small>Typical: ' + r.typical + '</small>' : ''}</span></li>`).join('') + '</ul>' : '<p class="caption">' + empty + '</p>'}</div>`;
      box.innerHTML = `<p class="caption peer-cohort">${result.count} other ${esc(e.format)} decks · ${date(result.first)} – ${date(result.last)}<br>Same archetype, prior 90 days through this event · 40–60 main, up to 15 extra/side, verified IDs.</p><div class="compare-grid">${rows('Common cards absent (≥60%)', result.missing, 'No common cards absent.', false)}${rows('Uncommon picks (≤20%)', result.uncommon, 'No uncommon picks.', true)}</div><p class="caption">Up to 6 per group, compared by section. Typical = most frequent copy count.</p>`;
    };
    const peerHash = location.hash;
    const savePeerComparison = () => {
      if (!compare.isConnected || location.hash !== peerHash) return;
      if (history.state?.decklabPeerCompareOpen !== compare.open)
        history.replaceState({ ...history.state, decklabPeerCompareOpen: compare.open }, '');
    };
    compare.addEventListener('toggle', () => { drawPeerComparison(); savePeerComparison(); });
    // A card link can leave immediately after opening the comparison.
    compare.addEventListener('click', event => { if (event.target.closest('a[href^="#"]')) savePeerComparison(); });
    compare.open = history.state?.decklabPeerCompareOpen === true;
    drawPeerComparison(); // Restore the evidence height before route() restores scrolling.
    const parts = [['Main Deck', d.main], ['Extra Deck', d.extra], ['Side Deck', d.side]], list = parts.filter(p => p[1].size).map(([label, m]) => `${label} (${L.size(m)})\n` + [...m].map(([i, n]) => `${n} ${nameOf(i)}`).join('\n')).join('\n\n');
    $('#copy').onclick = async e => { const b = e.currentTarget; try { await navigator.clipboard.writeText(list); b.textContent = 'Copied'; } catch (_) { b.textContent = 'Copy failed'; } setTimeout(() => { b.textContent = 'Copy decklist'; }, 2000); };
    $('#ydk').onclick = () => {
      if (!ydk.text) return;
      downloadText(ydk.text, L.ydkFilename(d.archetype, d.player, d.id));
    };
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
    const st = researchListState('events'), periods = [['all', 'All recorded'], ['30', '30 days'], ['90', '90 days'], SINCE_LIST];
    if (!periods.some(([key]) => key === st.period)) st.period = 'all';
    set(filters(st, 'Search events', 'Player, deck, event or card', true, true));
    $('#out').insertAdjacentHTML('beforebegin', `<div class="list-head type-range-head"><p class="caption" id="event-window" role="status"></p><div class="type-range-controls"><label class="sort-pick">Event<select id="event-kind"><option value="">All events</option>${L.EVENT_KINDS.map(([key, label]) => `<option value="${key}"${key === st.kind ? ' selected' : ''}>${label}</option>`).join('')}</select></label><label class="sort-pick">Period<select id="event-period">${periods.map(([key, label]) => `<option value="${key}"${key === st.period ? ' selected' : ''}>${label}</option>`).join('')}</select></label></div></div>`);
    const updateShare = researchListShare('events', st);
    bind(st, function draw() {
      // Use the same recorded calendar and verified list date as Deck Types.
      // Search and event kind don't shift the selected period.
      syncListPeriod($('#event-period'), st, 'all');
      const sample = typePeriod(st.fmt, st.period);
      const q = L.normalize(st.q), out = $('#out'), ds = (sample?.decks || []).filter(d => !st.kind || L.eventKind(ev(d).name) === st.kind);
      const list = matchingEvents(ds, st.q);
      $('#event-window').textContent = sample ? `${count(list.length, 'tournament')} · ${date(sample.start)} – ${date(sample.end)}` : 'No recorded tournaments.';
      $('#event-kind').onchange = e => { st.kind = e.target.value; st.page = 0; draw(); };
      $('#event-period').onchange = e => { st.period = e.target.value; st.page = 0; draw(); };
      st.page = Math.min(st.page, Math.max(0, Math.ceil(list.length / 24) - 1));
      updateShare();
      out.innerHTML = list.length ? `<div class="tiles">${list.slice(st.page * 24, st.page * 24 + 24).map(([i, all, n]) => eventTile(i, all, n, q ? st.q : '')).join('')}</div>` + pager(st, list.length, 24) : '<p class="caption">No tournaments match your filters.</p>'; step(out, st, draw);
    });
  }
  const eventLast = new Map(), eventVisits = new Map(), eventCardDepth = new Map();
  const emptyEventFilters = () => ({ query: '', cutoff: 0, section: '' });
  // Keep the last view for ordinary revisits, but copy it for each history
  // entry. A newer visit must not overwrite the filters of an older one.
  const stageEventQuery = (id, query) => eventLast.set(id, { ...(eventLast.get(id) || emptyEventFilters()), query, cutoff: 0 });
  const EVENT_CARDS_FROM = 8, EVENT_CARDS_SHOWN = 16, EVENT_CARDS_MORE = 32;
  // Carry only the query of a deliberately opened matching event, not other events' searches.
  view.addEventListener('click', e => {
    const a = e.target.closest?.('a[data-event-query]');
    if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) {
      const id = +a.hash.slice('#event/'.length);
      stageEventQuery(id, a.dataset.eventQuery);
    }
  });
  /** Which decks were here. With many, the most played get bars and the rest fold away, so the results stay near the top. */
  function eventTypes(ds, fmt) {
    const all = grouped(ds), top = all.filter(g => g.length > 1).slice(0, 5), href = g => typeHref(g[0].archetype, fmt);
    const chips = gs => `<p class="spread">${gs.map(g => `<a href="${href(g)}">${esc(g[0].archetype)}${g.length > 1 ? ` <b>${g.length}</b>` : ''}</a>`).join('')}</p>`;
    if (all.length < 7 || !(top[0]?.length > 2)) return `<section aria-label="Deck types here">${chips(all)}</section>`;
    const rest = all.slice(top.length);
    return `<section aria-label="Deck types here"><ol class="event-types">${top.map(g => `<li><a href="${href(g)}"><span>${esc(g[0].archetype)}</span><i style="--n:${g.length / top[0].length}"></i><b>${g.length}</b></a></li>`).join('')}</ol>${rest.length ? `<details class="data-details"><summary>${count(rest.length, 'more deck type')}</summary>${chips(rest)}</details>` : ''}</section>`;
  }
  /** A tournament's decks, best finish first. */
  const eventDecks = i => S.decks.filter(d => d.event === i).sort((a, b) => L.recordedPlace(a.placement) - L.recordedPlace(b.placement) || (a.player || '').localeCompare(b.player || ''));
  function eventPage(i) {
    // Decode the raw query string once, not the already-decoded route argument.
    const linked = location.hash.match(/^#event\/(\d+)\/filters\?(.*)$/);
    if (linked) i = linked[1];
    const e = S.events[+i]; if (!e) return missing('Tournament not found', 'events', 'Tournaments');
    const recordedRank = L.recordedPlace;
    const ds = eventDecks(+i), groups = new Map();
    const cuts = [4, 8, 16, 32, 64, 128];
    for (const d of ds) { const n = cuts.find(n => recordedRank(d.placement) <= n), k = n ? `Top ${n}` : 'Other results'; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(d); }
    // Only offer cutoffs that narrow the recorded lists; All includes other and unknown finishes.
    const options = cuts.filter(n => groups.has(`Top ${n}`) && ds.some(d => recordedRank(d.placement) > n));
    let visit = history.state?.decklabEventVisit;
    if (linked || visit?.id !== +i || typeof visit.key !== 'string') {
      visit = { id: +i, key: `${visitPrefix}:${++visitSerial}` };
      // Normalize a shared link to the ordinary route without losing its own
      // history entry. Subsequent edits belong to that visit.
      history.replaceState({ ...history.state, decklabEventVisit: visit }, '', `#event/${i}`);
    }
    const filters = linked ? L.readEventResultLink(linked[2], options, ds.length >= EVENT_CARDS_FROM)
      : eventVisits.get(visit.key) || { ...(eventLast.get(+i) || emptyEventFilters()) };
    if (ds.length <= 1) filters.query = '';
    if (!options.includes(filters.cutoff)) filters.cutoff = 0;
    if (ds.length < EVENT_CARDS_FROM) filters.section = '';
    eventVisits.set(visit.key, filters);
    eventLast.set(+i, filters);
    let cutoff = filters.cutoff;
    const place = p => recordedRank(p) === 1 ? 'Winner' : recordedRank(p) === 2 ? 'Runner-Up' : /^(\d+(st|nd|rd|th) place)$/i.test(p) ? p : '';
    const row = d => `<a class="tile row" href="#deck/${d.id}"${art(d.tileArt)}><span><b>${place(d.placement) ? place(d.placement) + ' · ' : ''}${esc(d.player || 'Unknown player')}</b>${esc(d.archetype)}</span></a>`;
    set(`<a class="btn back" href="#events">← Events</a><div class="event-heading"><h2>${esc(e.name)}</h2><div>${date(e.date)} · ${e.format}</div>${ds.length > 1 ? eventTypes(ds, e.format) : ''}</div>${ds.length > 1 ? `<div class="event-result-filters"><label class="field event-find"><input type="search" id="event-find" aria-label="Find a player, deck or card" placeholder="Player, deck or card" value="${esc(filters.query)}" maxlength="128" autocomplete="off" aria-describedby="multi-search-hint"><small id="multi-search-hint" class="caption">Join terms: Ash + Droll</small></label>${options.length ? `<label class="field event-placement"><select id="event-placement" aria-label="Placement"><option value="0">All finishes</option>${options.map(n => `<option value="${n}"${n === cutoff ? ' selected' : ''}>Top ${n}</option>`).join('')}</select></label>` : ''}</div><div class="event-result-status"><p class="caption" id="event-matches" role="status"></p><button class="btn" id="event-link" type="button" aria-live="polite" hidden>Copy link</button></div>` : ''}${ds.length >= EVENT_CARDS_FROM ? `<details class="data-details" id="event-cards"${filters.section ? ' open' : ''}><summary>Most played cards</summary><div class="seg" role="group" aria-label="Deck section">${['all', 'main', 'extra', 'side'].map(s => `<button data-section="${s}">${sectionName(s)}</button>`).join('')}</div><p class="caption" role="status" hidden></p><div id="event-card-grid" class="ygo-grid home-rising"></div><button class="btn" id="event-more" type="button" aria-controls="event-card-grid" hidden></button></details>` : ''}<div id="event-results"></div>`);
    const box = $('#event-find'), placement = $('#event-placement'), cards = $('#event-cards'), link = $('#event-link');
    const linkQuery = () => L.eventResultLink(box?.value || '', cutoff, cards?.open ? filters.section || 'all' : '');
    const syncLink = () => { if (link) link.hidden = !linkQuery(); };
    if (link) link.onclick = async () => {
      try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#event/${i}/filters?${linkQuery()}`); link.textContent = 'Copied'; }
      catch (_) { link.textContent = 'Copy failed'; }
      setTimeout(() => { link.textContent = 'Copy link'; }, 2000);
    };
    let matchingDecks = [], shown = eventCardDepth.get(visit.key) || EVENT_CARDS_SHOWN;
    const more = $('#event-more');
    const resetCards = () => { shown = EVENT_CARDS_SHOWN; eventCardDepth.delete(visit.key); };
    /** Count exactly the shown results, by section; the denominator is the matching recorded lists. */
    const drawCards = () => {
      syncLink();
      if (!cards?.open) return;
      const section = filters.section || 'all', { ranked, total } = L.mostPlayed(matchingDecks, section);
      for (const b of cards.querySelectorAll('[data-section]')) b.setAttribute('aria-pressed', b.dataset.section === section);
      cards.querySelector('.ygo-grid').innerHTML = ranked.slice(0, shown).map(([id, n]) => item(id, e.format, '', `<span class="usage-label">${n} of ${count(total, 'deck')}</span>`)).join('');
      const remaining = Math.max(0, ranked.length - shown);
      more.hidden = !remaining;
      more.textContent = remaining ? `Show ${Math.min(remaining, EVENT_CARDS_MORE)} more` : '';
      const status = cards.querySelector('.caption');
      status.textContent = ranked.length ? '' : total ? 'No cards in this section.' : 'No matching decks.';
      status.hidden = !!ranked.length;
    };
    if (cards) {
      cards.ontoggle = () => {
        if (!cards.isConnected) return;
        // Closing a non-All section restores All on reopening, as before.
        if (!cards.open && filters.section && filters.section !== 'all') resetCards();
        filters.section = cards.open ? filters.section || 'all' : ''; drawCards();
      };
      cards.querySelector('.seg').onclick = ev => {
        const b = ev.target.closest('[data-section]');
        if (b && b.dataset.section !== (filters.section || 'all')) { resetCards(); filters.section = b.dataset.section; drawCards(); }
      };
      more.onclick = () => {
        const previous = shown; shown += EVENT_CARDS_MORE; eventCardDepth.set(visit.key, shown);
        drawCards(); cards.querySelectorAll('.ygo-item')[previous]?.focus({ preventScroll: true });
      };
    }
    const draw = () => {
      const q = L.normalize(box?.value || ''), matches = L.deckSearchMatcher(box?.value || '', S.byId, S.aliases);
      matchingDecks = [];
      $('#event-results').innerHTML = [...groups].map(([k, g]) => {
        const results = g.filter(d => (!cutoff || recordedRank(d.placement) <= cutoff) && matches(d));
        matchingDecks.push(...results);
        return results.length ? `<h3 class="tournament-placement-group">${k}</h3>${results.map(row).join('')}` : '';
      }).join('');
      if (box) $('#event-matches').textContent = q || cutoff ? matchingDecks.length ? `${matchingDecks.length} of ${ds.length} decks` : 'No matching decks.' : '';
      drawCards();
    };
    if (box) box.oninput = () => { resetCards(); filters.query = box.value; draw(); };
    if (placement) placement.onchange = () => { resetCards(); filters.cutoff = cutoff = +placement.value; draw(); };
    draw();
  }

  /* ---- home and market ---- */
  const newsTiles = list => `<div class="news-grid">${list.map(([title, url, summary, image, day]) => `<a class="news-tile" href="${esc(url)}" target="_blank" rel="noopener"><div class="news-art">${image ? `<img src="${esc(image)}" alt="" loading="lazy" decoding="async">` : ''}</div><div class="news-copy"><span class="news-meta">YGOrganization${day ? ' · ' + date(day) : ''}</span><h3>${esc(title)}</h3><p>${esc(summary)}</p><span class="news-read">Read ↗</span></div></a>`).join('')}</div>`;
  const heading = (title, route, more, q, fmt) => `<div class="home-head"><h2>${title}</h2><a href="#${route}"${q == null ? '' : ` data-find="${esc(q)}"`}${fmt ? ` data-card-format="${esc(fmt)}"` : ''}>${more} →</a></div>`;
  const byEvent = ds => { const m = new Map(); for (const d of ds) { if (!m.has(d.event)) m.set(d.event, []); m.get(d.event).push(d); } return [...m].sort((a, b) => S.events[b[0]].date.localeCompare(S.events[a[0]].date) || b[1].length - a[1].length || S.events[b[0]].name.localeCompare(S.events[a[0]].name)); };
  /** Cards and deck types with names close to a search that found nothing. */
  function didYouMean(text) {
    const cs = closeCards(text, S.cards, 'TCG'), ts = closeTypes(text, S.decks).slice(0, 4);
    return cs.length || ts.length ? '<div class="home-head" role="status"><h2>Did you mean</h2></div>' + (cs.length ? `<div class="ygo-grid">${cs.map(c => item(c.id, 'TCG', '')).join('')}</div>` : '') + (ts.length ? typeTiles(ts) : '') : '';
  }
  function findNamed(text) {
    const q = L.normalize(text), matchName = L.cardNameMatcher(text, S.byId, S.aliases), seen = popular('TCG').seen;
    return { cs: S.cards.filter(matchName).sort((a, b) => (b.norm === q) - (a.norm === q) || (seen.get(b.id) || 0) - (seen.get(a.id) || 0) || a.name.localeCompare(b.name)),
      ts: grouped(S.decks.filter(d => L.normalize(d.archetype).includes(q))) };
  }
  function findAll(text) {
    const { cs, ts } = findNamed(text), es = matchingEvents(S.decks, text);
    // Home searches the whole catalog. Send the user to a format with real
    // matches, and don't call a subset "all" when some cards are outside it.
    const fmt = FORMATS.find(f => cs.some(c => inPool(c, f)));
    const cardsHeading = fmt ? heading('Cards', 'cards', `${cs.every(c => inPool(c, fmt)) ? 'All ' : ''}${fmt} matches`, text, fmt)
      : '<div class="home-head"><h2>Cards</h2></div>';
    return (cs.length ? cardsHeading + `<div class="ygo-grid">${cs.slice(0, 8).map(c => item(c.id, 'TCG', '')).join('')}</div>` : '')
      + (ts.length ? (ts.length > 4 ? heading('Deck types', 'types', `See ${count(ts.length, 'deck type')}`, text) : '<div class="home-head"><h2>Deck types</h2></div>') + typeTiles(ts.slice(0, 4)) : '')
      + (es.length ? heading('Tournaments', 'events', `See ${count(es.length, 'tournament')}`, text) + `<div class="tiles">${es.slice(0, 4).map(([i, ds, n]) => eventTile(i, ds, n, text)).join('')}</div>` : '')
      || didYouMean(text) || '<p class="caption">No matches. Try another search.</p>';
  }
  /** Home's card row. Each view lists the same cards, in the same order, as Card Search does with `search`. */
  const HOME_CARDS = {
    Rising: { search: { fmt: 'TCG', sort: 'Rising' }, list() {
      const trends = cardTrends('TCG', 'all');
      return [trends || new Map(), c => trends.get(c.id).change > 0, c => trends.get(c.id).change, c => trendLabel(trends.get(c.id))];
    } },
    New: { search: { fmt: 'TCG', sort: NEW_CARDS }, list() {
      const found = newCards('TCG', 'all') || new Map();
      return [found, () => true, () => 0, c => `<span class="usage-label">${count(found.get(c.id), 'deck')}</span>`];
    } },
    'OCG only': { search: { fmt: 'OCG', limit: 'ocg' }, list() {
      const { seen } = popular('OCG');
      return [seen, ocgOnly, () => 0, c => `<span class="usage-label">${count(seen.get(c.id), 'deck')}</span>`];
    } }
  };
  function homeCards(name) {
    const { search: { fmt }, list } = HOME_CARDS[name], [from, fits, rank, label] = list(), seen = popular(fmt).seen;
    return S.cards.filter(c => from.has(c.id) && fits(c) && inPool(c, fmt)).sort((a, b) => rank(b) - rank(a) || (seen.get(b.id) || 0) - (seen.get(a.id) || 0) || a.name.localeCompare(b.name))
      .slice(0, 8).map(c => item(c.id, fmt, '', label(c))).join('');
  }
  function cardRow() {
    const names = Object.keys(HOME_CARDS).filter(homeCards); if (!names.length) return '';
    const now = names.includes(S.ui.homeCards) ? S.ui.homeCards : names[0];
    return `<div class="home-head"><h2>Cards to watch</h2><a href="#cards" data-home-all>See all →</a></div><div class="seg home-cards" role="group" aria-label="Cards to watch">${names.map(n => `<button data-home-cards="${n}" aria-pressed="${n === now}">${n}</button>`).join('')}</div><div class="ygo-grid home-rising">${homeCards(now)}</div>`;
  }
  function news() {
    set(`<section class="home-find"><h1>Find cards &amp; decks</h1><input type="search" id="find" aria-label="Search cards by name or ID, decks, players and tournaments" placeholder="Card, ID, deck, player, event" value="${esc(S.ui.find || '')}" maxlength="128" autocomplete="off"></section><div id="out"></div>`);
    const tcg = S.decks.filter(d => ev(d).format === 'TCG');
    const recentTCG = L.recordedPeriod(tcg, ev, 'TCG', 30);
    const topTCG = () => `<section aria-label="Top TCG decks">${heading('Top TCG decks', 'types', 'All deck types', '')}${recentTCG ? `<p class="caption home-deck-window">${dateRange(recentTCG.start, recentTCG.end)} · ${count(recentTCG.decks.length, 'deck')}</p>${typeTiles(grouped(recentTCG.decks).slice(0, 4))}` : '<p class="caption">No recorded TCG decks.</p>'}</section>`;
    const overview = () => followedTiles() + heading('Latest TCG tournaments', 'events', 'All tournaments', '') + `<div class="tiles">${byEvent(tcg).slice(0, 4).map(([i, ds]) => eventTile(i, ds)).join('')}</div>`
      + topTCG()
      + cardRow() + '<div class="home-head"><h2>Card news</h2></div><div id="news"><p class="caption">Loading news…</p></div>';
    const fill = () => { const box = $('#news'); if (box) box.innerHTML = newsTiles(S.home.news); };
    const draw = () => {
      if (L.normalize(S.ui.find)) { $('#out').innerHTML = findAll(S.ui.find); return; }
      $('#out').innerHTML = overview();
      if (S.home) fill(); else home().then(h => { S.home = h; fill(); }).catch(() => { const box = $('#news'); if (box) box.innerHTML = '<p class="caption">News could not be loaded. Reload the page to try again.</p>'; });
    };
    $('#find').oninput = e => { S.ui.find = e.target.value; draw(); };
    // "See all" carries the search over to the full page.
    $('#out').onclick = e => {
      const tab = e.target.closest('[data-home-cards]');
      if (tab) {
        S.ui.homeCards = tab.dataset.homeCards; hidePeek();
        $('#out').querySelectorAll('[data-home-cards]').forEach(b => b.setAttribute('aria-pressed', b === tab));
        $('.home-rising').innerHTML = homeCards(S.ui.homeCards); return;
      }
      if (e.target.closest('[data-home-all]')) {
        const name = $('[data-home-cards][aria-pressed="true"]').dataset.homeCards;
        S.ui.cards = { ...S.ui.cards, q: '', searchIn: 'Name', kind: 'All cards', sort: 'Most played', section: 'all', attribute: '', race: '', scale: '', atk: '', def: '', monsterFiltersOpen: false, limit: '', pointsCap: '', page: 0, ...HOME_CARDS[name].search }; return;
      }
      const a = e.target.closest('[data-find]'); if (!a) return;
      // Home search starts a new visit, not an edit of the previous one.
      const route = a.hash.slice(1);
      S.ui[route] = { ...S.ui[route] };
      const st = S.ui[route]; st.q = a.dataset.find; st.page = 0;
      if (a.hash === '#types') { st.fmt = 'All'; st.period = 'all'; st.sort = ''; return; }
      if (a.hash === '#events') { st.period = 'all'; st.fmt = 'All'; }
      if (a.hash === '#cards') {
        st.fmt = FORMATS.includes(a.dataset.cardFormat) ? a.dataset.cardFormat : 'TCG';
        st.section = 'all'; st.searchIn = 'Name'; st.attribute = st.race = st.scale = st.atk = st.def = '';
        st.monsterFiltersOpen = false; st.pointsCap = st.limit = '';
      }
      delete st.kind; delete st.sort;
    };
    draw();
  }
  // Preserve parenthesized names when they are real catalog names; otherwise resolve the printing suffix.
  function marketProduct(full, byName) {
    const print = byName.has(L.normalize(full)) ? '' : full.match(/\s*\(([^)]*)\)\s*$/)?.[1] || '';
    const name = print ? full.replace(/\s*\([^)]*\)\s*$/, '') : full;
    return { print, name, id: byName.get(L.normalize(name)) };
  }
  const marketVisits = new Map();
  async function market() {
    const prefix = '#market/filters?';
    const linked = location.hash.startsWith(prefix) ? location.hash.slice(prefix.length) : null;
    // Each Market history entry owns its filters. New visits can inherit
    // the latest view, but editing one must never change an earlier visit.
    // Keep keystrokes in memory, not repeated History API writes on phones.
    let visit = history.state?.decklabMarketVisit;
    if (linked !== null || typeof visit !== 'string' || !marketVisits.has(visit)) {
      visit = `${visitPrefix}:${++visitSerial}`;
      history.replaceState({ ...history.state, decklabMarketVisit: visit }, '', linked !== null ? '#market' : location.href);
    }
    const here = location.hash;
    const st = linked !== null ? L.readMarketResearchLink(linked) : marketVisits.get(visit) || { band: S.ui.band, query: S.ui.marketQuery };
    marketVisits.set(visit, st);
    const remember = () => { S.ui.band = st.band; S.ui.marketQuery = st.query; };
    remember();
    set('<p class="caption" role="status">Loading rankings…</p>');
    const loading = $('[role="status"]');
    let rendering = false;
    const active = () => here === location.hash && (loading.isConnected || rendering);
    try { const [{ market: m }] = await Promise.all([S.home || home(), currentPrices()]); if (!active()) return;
      rendering = true;
      const byName = new Map(S.cards.map(c => [c.norm, c.id]));
      if (!m.bands[st.band]) { st.band = 0; remember(); }
      set(`<h2 class="sub" style="margin-top:6px">Best sellers</h2><p class="caption market-snapshot">${esc(priceSnapshot().note)} · USD</p><p class="caption historical-caption">Ranked by copies sold · ${esc(m.period)}</p><label class="field market-search">Search rankings<input id="market-search" type="search" placeholder="Card, set or rarity" value="${esc(st.query)}" maxlength="128"></label><div class="bands" role="group" aria-label="Historical average sale price range"><span class="caption band-label">Report avg.</span>${m.bands.map((b, i) => `<button class="btn" data-band="${i}">${esc(b.label)}</button>`).join('')}</div><div class="list-share" hidden><button type="button" class="btn" id="market-link" aria-live="polite">Copy link</button></div><div id="out"></div>`);
      const link = $('#market-link');
      link.onclick = async () => {
        try { await navigator.clipboard.writeText(`${location.href.split('#')[0]}#market/filters?${L.marketResearchLink(st)}`); link.textContent = 'Copied'; }
        catch (_) { link.textContent = 'Copy failed'; }
        setTimeout(() => { link.textContent = 'Copy link'; }, 2000);
      };
      const sale = ([r, full, setName, price], i) => {
        const { print, name, id } = marketProduct(full, byName), top = i < 3, quoted = marketRows(full, setName);
        const identities = [...new Set(quoted.map(r => [r.number, priceNorm(print) === priceNorm(r.rarity) ? null : r.rarity, r.edition].filter(Boolean).join(' · ')))];
        const body = `<span class="sale-rank">${r}</span><span class="sale-pic">${id ? `<img src="${IMG}cards_small/${id}.jpg" alt="" width="168" height="246"${top ? '' : ' loading="lazy"'} decoding="async">` : ''}</span><span class="sale-copy"><b>${esc(name)}</b>${print ? `<em>${esc(print)}</em>` : ''}<span>${esc(setName)}</span>${identities.map(label => `<small>${esc(label)}</small>`).join('')}${!id ? '<small>Card detail unavailable</small>' : ''}</span><span class="sale-price">${marketValues(quoted)}<small class="historical-price">Report avg. ${esc(saleMoney(price))}</small></span>`;
        return `<li${top ? ' class="top"' : ''}>${id ? `<a class="sale" href="#card/${id}" data-card="${id}" data-img="${id}" data-sale-price="${Number.isFinite(price) ? price : ''}" data-sale-product="${esc(full)}" data-sale-set="${esc(setName)}" data-sale-period="${esc(m.period)}"${top ? art(id) : ''}>${body}</a>` : `<div class="sale">${body}</div>`}</li>`;
      };
      const draw = () => {
        hidePeek();
        const b = m.bands[st.band], words = L.normalize(st.query).split(' ').filter(Boolean), searching = words.length > 0;
        $('.bands').hidden = searching;
        link.parentElement.hidden = !L.marketResearchLink(st);
        view.querySelectorAll('[data-band]').forEach(x => x.setAttribute('aria-pressed', +x.dataset.band === st.band));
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
      $('#market-search').oninput = e => { st.query = e.target.value; remember(); draw(); };
      view.querySelectorAll('[data-band]').forEach(x => x.onclick = () => { st.band = +x.dataset.band; remember(); draw(); }); draw();
    } catch (_) { if (active()) set('<p class="caption" role="status">Rankings could not be loaded. Reload the page to try again.</p>'); }
  }
  function missing(title, route, label) { set(`<h2 class="sub">${title}</h2><a class="btn" href="#${route}">Go to ${label}</a>`); }

  /* ---- routing: Back returns to the same filters, page and scroll position ---- */
  const routes = { home: news, cards, card, types, type, compare, deck, events, event: eventPage, market, banlist }, parent = { card: 'cards', type: 'types', compare: 'types', deck: 'events', event: 'events' };
  const scrolls = new Map(), lastScrolls = new Map();
  let current = null, currentScrollVisit = null;
  // Back and Forward restore the individual history entry. Plain fallback
  // links (such as ← Decks) can still use the last position on that route.
  const rememberScroll = y => {
    if (current === null || currentScrollVisit === null) return;
    scrolls.set(currentScrollVisit, y); lastScrolls.set(current, y);
  };
  const titles = { cards: 'Card Search', types: 'Deck Types', events: 'Tournaments', market: 'Market', banlist: 'Ban & point lists' };
  try { const saved = JSON.parse(sessionStorage.getItem('decklab-research-ui') || '{}'); for (const k in S.ui) if (typeof saved[k] === typeof S.ui[k]) S.ui[k] = typeof saved[k] === 'object' ? { ...S.ui[k], ...saved[k] } : saved[k]; } catch (_) {}
  addEventListener('pagehide', () => { try { sessionStorage.setItem('decklab-research-ui', JSON.stringify(S.ui)); } catch (_) {} });
  history.scrollRestoration = 'manual';
  addEventListener('scroll', () => {
    // A browser may move the viewport while navigating to another entry;
    // that motion must not overwrite the viewport of the page being left.
    if (location.hash === current && history.state?.decklabScrollVisit === currentScrollVisit) rememberScroll(scrollY);
  }, { passive: true });
  // A visible format is meaningful on research screens, not generic searches.
  // Resolve it at the point of activation, including text-only card links.
  function sourceCardFormat(a) {
    if (!a?.hash.startsWith('#card/') || !view.contains(a)) return '';
    const source = view.dataset.route, part = (current || '').split('/')[1];
    if (source === 'cards' || source === 'banlist') return S.ui[source].fmt;
    if (source === 'card') return cardUsage.get(+part)?.fmt;
    if (source === 'type' || source === 'compare') return part;
    if (source === 'event') return S.events[+part]?.format;
    if (source === 'deck') {
      const d = S.decks.find(d => d.id === +part); return d && ev(d).format;
    }
    if (source === 'home' && a.closest('.home-rising')) return HOME_CARDS[$('[data-home-cards][aria-pressed="true"]')?.dataset.homeCards]?.search.fmt;
    return '';
  }
  function sourceMarketPrinting(a) {
    if (view.dataset.route !== 'market' || !view.contains(a) || !a?.matches('a.sale[data-sale-product][data-sale-set]')) return null;
    return { product: a.dataset.saleProduct, set: a.dataset.saleSet };
  }
  let clicked = false, clickedHash = '', clickedScroll = 0, clickedCardFormat = '', clickedPrinting = null, clickedCardList = null;
  const clearClick = () => { clicked = false; clickedHash = clickedCardFormat = ''; clickedPrinting = clickedCardList = null; };
  document.addEventListener('click', e => {
    const a = e.target.closest?.('a[href^="#"]');
    clicked = !!a && !a.matches('.back') && !e.defaultPrevented && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && (!a.target || a.target === '_self') && a.hash !== location.hash;
    clickedHash = clicked ? a.hash : '';
    clickedCardFormat = clicked ? sourceCardFormat(a) : '';
    clickedPrinting = clicked ? sourceMarketPrinting(a) : null;
    clickedCardList = clicked && a.hash.startsWith('#deck/') ? cardListContexts.get(a.closest('#usage-lists')) || null : null;
    if (clicked) clickedScroll = scrollY;
  });
  let restoreController = null;
  function route(moved, resetScroll = false) {
    restoreController?.abort(); restoreController = null;
    if (clickedHash !== location.hash) clearClick();
    hidePeek();
    // Legacy builder links go to research without loading their drafts or adding history.
    if (/^#(?:check|owned)(?:\/|$)/.test(location.hash)) history.replaceState(null, '', '#types');
    const [r, ...rest] = location.hash.slice(1).split('/'), name = Object.hasOwn(routes, r) ? r : 'home';
    document.querySelectorAll('nav a').forEach(a => { if (a.hash === '#' + (parent[name] || name)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    let arg = rest.join('/'); try { arg = decodeURIComponent(arg); } catch (_) {}
    // The touch browser may scroll again while following a link. Remember the
    // point where it was activated, not a later scroll event from the navigation.
    if (clicked && current !== null && current !== location.hash) rememberScroll(clickedScroll);
    if ((name === 'card' || name === 'deck') && clicked && current !== null && current !== location.hash) {
      const key = name === 'card' ? 'decklabCardReturn' : 'decklabDeckReturn';
      const next = { ...history.state, [key]: current || '#home' };
      if (name === 'card') next.decklabCardVisit = newCardVisit(arg, clickedCardFormat, clickedPrinting);
      // Read the displayed event rows before replacing the view. Keep the exact
      // filter result set on this deck visit, not on direct links or later visits.
      if (name === 'deck' && view.dataset.route === 'event') {
        const ids = [...view.querySelectorAll('#event-results a[href^="#deck/"]')].map(a => +a.hash.slice(6));
        if (ids.includes(+arg)) next.decklabEventDeckIds = ids;
      }
      if (name === 'deck' && clickedCardList?.ids.includes(+arg)) next.decklabCardListOrder = clickedCardList;
      history.replaceState(next, '');
    }
    current = currentScrollVisit = paper = null; view.dataset.route = name; const rendered = routes[name](arg);
    const heading = titles[name] || (name !== 'home' && $('h1,h2')?.textContent); document.title = (heading ? heading + ' · ' : '') + 'Yu-Gi-Oh! Deck Lab';
    const hash = location.hash;
    // Assign after rendering because shared links may normalize their hash.
    let visit = history.state?.decklabScrollVisit;
    if (typeof visit !== 'string') {
      visit = `${visitPrefix}:${++visitSerial}`;
      history.replaceState({ ...history.state, decklabScrollVisit: visit }, '');
    }
    const offset = clicked || resetScroll ? 0 : scrolls.get(visit) ?? lastScrolls.get(hash) ?? 0;
    if (moved) {
      view.focus({ preventScroll: true }); scrollTo(0, offset);
      // Text, prices, rankings and searches can change a page's height after the
      // first scroll (especially on phones). Restore again after they settle,
      // unless the person has already interacted or gone somewhere else.
      if ((name === 'card' || name === 'type' || name === 'market') && !clicked && offset > 0) {
        const controller = restoreController = new AbortController();
        for (const event of ['pointerdown', 'touchstart', 'wheel', 'keydown']) addEventListener(event, () => controller.abort(), { once: true, passive: true, signal: controller.signal });
        Promise.resolve(rendered).then(() => {
          if (!controller.signal.aborted && currentScrollVisit === visit) scrollTo(0, offset);
        }).catch(() => {}).finally(() => controller.abort());
      }
    }
    current = hash; currentScrollVisit = visit;
    // Record even a zero offset: the browser may not emit a scroll event if
    // both pages were already at the top.
    rememberScroll(moved ? offset : scrollY);
    clearClick();
  }

  /* ---- search from any page ---- */
  const quick = document.getElementById('quick'), quickBox = document.getElementById('quick-find'), quickOut = document.getElementById('quick-out'), quickOpen = document.getElementById('quick-open');
  function quickResults(text) {
    const q = L.normalize(text); if (!q) return '';
    const row = (href, name, about, pic, query) => `<a class="quick-row" href="${href}"${query ? ` data-event-query="${esc(query)}"` : ''}>${pic ? `<img src="${IMG}cards_small/${+pic}.jpg" alt="" width="34" height="50" decoding="async">` : ''}<span><b>${esc(name)}</b><small>${esc(about)}</small></span></a>`;
    const group = (title, rows) => rows.length ? `<h2>${title}</h2>${rows.join('')}` : '';
    const cards = cs => cs.map(c => row(`#card/${c.id}`, c.name, / Card$/.test(c.type) ? `${c.race} ${c.type.replace(' Card', '')}` : [c.type, c.race].filter(Boolean).join(' · '), c.id));
    const types = ts => ts.map(g => { const f = ev(g[0]).format; return row(typeHref(g[0].archetype, f), g[0].archetype, `${f} · ${count(g.length, 'deck')}`, g.find(d => d.tileArt)?.tileArt); });
    const { cs, ts } = findNamed(text), named = byEvent(S.decks).filter(([i]) => L.normalize(S.events[i].name).includes(q));
    // Decks and players also match tournaments. Those only help when nothing has that name.
    const inside = !named.length && !cs.length && !ts.length;
    const es = (inside ? matchingEvents(S.decks, text) : named).slice(0, 3).map(([i]) => row(`#event/${i}`, S.events[i].name, `${date(S.events[i].date)} · ${S.events[i].format}`, null, inside && text));
    if (cs.length || ts.length || es.length) return group('Deck types', types(ts.slice(0, 3))) + group('Cards', cards(cs.slice(0, 5))) + group('Tournaments', es) + '<a class="quick-all" href="#home">All results →</a>';
    return group('Did you mean', [...cards(closeCards(text, S.cards, 'TCG').slice(0, 4)), ...types(closeTypes(text, S.decks).slice(0, 2))]) || '<p class="caption">No matches.</p>';
  }
  function openQuick() {
    hidePeek();
    if (view.dataset.route === 'home') { scrollTo(0, 0); $('#find').focus(); $('#find').select(); return; }
    if (!quick.open) quick.showModal();
    quickBox.focus(); quickBox.select();
  }
  quickBox.oninput = () => { quickOut.innerHTML = quickResults(quickBox.value); quickOut.scrollTop = 0; };
  quickOpen.onclick = openQuick;
  document.getElementById('quick-close').onclick = () => quick.close();
  quick.addEventListener('click', e => {
    const a = e.target.closest('a');
    if (a?.matches('.quick-all')) S.ui.find = quickBox.value;
    if (a?.dataset.eventQuery) { stageEventQuery(+a.hash.slice(7), a.dataset.eventQuery); }
    if (a || e.target === quick) quick.close(); // outside the box counts as the dialog itself
  });
  quick.addEventListener('keydown', e => {
    const links = [...quickOut.querySelectorAll('a')], at = links.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); quick.close(); } // the box would only clear itself
    else if (e.key === 'Enter' && e.target === quickBox) { e.preventDefault(); if (!e.isComposing) links[0]?.click(); }
    else if (e.key === 'ArrowDown' && links.length) { e.preventDefault(); links[Math.min(at + 1, links.length - 1)].focus(); }
    else if (e.key === 'ArrowUp' && at >= 0) { e.preventDefault(); (links[at - 1] || quickBox).focus(); }
  });

  /* ---- back to top, and "/" to search ---- */
  const topBtn = document.getElementById('top');
  addEventListener('scroll', () => { topBtn.hidden = scrollY < 900; }, { passive: true });
  topBtn.onclick = () => { scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); view.focus({ preventScroll: true }); };
  addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'k' && !quickOpen.hidden) { e.preventDefault(); openQuick(); return; }
    if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input,select,textarea')) return;
    // The card's optional list filter must not replace the global page shortcut.
    const box = $('input[type=search]:not(#usage-list-find)'); if (box) { e.preventDefault(); box.focus(); box.select(); } else if (!quickOpen.hidden) { e.preventDefault(); openQuick(); }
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
      // Only override explicitly verified restrictions, points or releases. Never infer unlisted status.
      if (formatLists?.version === 1 && formatLists.formats) {
        S.formatLists = formatLists; S.formatLimits = {}; S.formatReleased = {};
        for (const fmt of FORMATS) {
          const source = formatLists.formats[fmt], rows = source?.rows;
          if (!Array.isArray(rows) || !rows.length || !rows.every(r => Array.isArray(r) && r.length === 2 &&
            Number.isSafeInteger(r[0]) && r[0] > 0 && Number.isSafeInteger(r[1]) &&
            (fmt === 'Genesys' ? r[1] > 0 : r[1] >= 0 && r[1] <= 2)) ||
            new Set(rows.map(r => r[0])).size !== rows.length) continue;
          S.formatLimits[fmt] = new Map(rows);
          const released = source.released;
          if (fmt !== 'Genesys' && Array.isArray(released) && released.every(r => Array.isArray(r) && r.length === 2 &&
              Number.isSafeInteger(r[0]) && S.byId.has(r[0]) && !S.formatLimits[fmt].has(r[0]) &&
              typeof r[1] === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(r[1]) && r[1] <= source.effective) &&
              new Set(released.map(r => r[0])).size === released.length) {
            S.formatReleased[fmt] = new Set(released.map(r => r[0]));
          }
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
      const currentEntry = () => location.hash === current && history.state?.decklabScrollVisit === currentScrollVisit;
      addEventListener('hashchange', event => {
        // Back can arrive before the earlier hashchange. Never let that stale
        // event rerender the returned visit or reset its position.
        if (event.newURL === location.href && !currentEntry()) route(true);
      });
      addEventListener('popstate', () => {
        if (clickedHash !== location.hash) clearClick();
        if (currentEntry()) { clearClick(); return; }
        // With manual scroll restoration, popstate still sees the departing
        // view, before the browser's hash change can move it.
        if (!clicked) rememberScroll(scrollY);
        // Render this entry now, so a rapid Back/Forward still has the
        // clicked route's own format, printing and return state. Same-hash
        // visits without a hashchange are handled here too.
        route(true);
      });
      route(); quickOpen.hidden = false;
    } catch (e) { console.error(e); set('<h2 class="sub">Deck Lab couldn\'t load</h2><p class="caption">The card data didn\'t download. Check your connection and reload the page.</p>'); }
  })();
})();
