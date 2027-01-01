/* Deck Lab browser research engine. The optional parity script checks the statistical sample. */
(function (root, make) {
  if (typeof module === 'object' && module.exports) module.exports = make();
  else root.DeckLab = make();
})(this, function () {
  'use strict';
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const normalize = v => String(v ?? '').normalize('NFKD').toLowerCase().replace(/\p{M}/gu, '').replace(/[^a-z0-9]+/g, ' ').trim();
  /** Resolve an exact printed passcode or exported artwork ID; otherwise search names. */
  const cardNameMatcher = (value, known, aliases = {}) => {
    const raw = String(value ?? '').trim(), q = normalize(raw);
    // Numeric text such as "39" still finds Number 39 by name unless it is a known card ID.
    const code = /^\d{1,10}$/.test(raw) ? Number(raw) : 0;
    const id = code > 0 && code <= 0xffffffff
      ? known.has(code) ? code : Object.hasOwn(aliases, code) && known.has(aliases[code]) ? aliases[code] : null
      : null;
    return c => !!c && (id === null ? c.norm.includes(q) : c.id === id);
  };
  /** Edits (a letter added, dropped, changed or swapped with its neighbor) between two words, or `most + 1` once it's past `most`. */
  function wordDistance(a, b, most) {
    if (Math.abs(a.length - b.length) > most) return most + 1;
    let before = [], last = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const row = [i];
      for (let j = 1; j <= b.length; j++) {
        row[j] = Math.min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
      }
      if (Math.min(...row) > most) return most + 1;
      [before, last] = [last, row];
    }
    return last[b.length];
  }
  /**
   * Names a misspelled or incomplete search probably meant, best first. Every word typed must be close to a word in the name,
   * in any order. Short words and numbers get no typos. `weight` breaks ties, so popular cards come first.
   */
  function closestNames(value, rows, nameOf, weight = () => 0, limit = 8) {
    const words = normalize(value).split(' ').filter(Boolean), joined = words.join('');
    if (joined.length < 3) return [];
    const typos = w => /\d/.test(w) || w.length < 4 ? 0 : w.length < 7 ? 1 : 2;
    const memo = words.map(() => new Map());
    const cost = (i, name) => {
      if (memo[i].has(name)) return memo[i].get(name);
      const w = words[i], most = typos(w), whole = wordDistance(w, name, most);
      // Someone still typing has only the start of a word.
      const start = name.length > w.length && w.length > 1 ? wordDistance(w, name.slice(0, w.length), most) : most + 1;
      const best = Math.min(whole > most ? Infinity : whole, start > most ? Infinity : start + .25);
      memo[i].set(name, best);
      return best;
    };
    const most = typos(joined), found = [];
    for (const row of rows) {
      const name = normalize(nameOf(row)), parts = name.split(' ');
      let score = 0;
      for (let i = 0; i < words.length && score < Infinity; i++) score += Math.min(...parts.map(part => cost(i, part)));
      // The whole name, or "blueeyes" for "Blue-Eyes".
      const run = name.replace(/ /g, ''), whole = wordDistance(joined, run, most);
      if (whole <= most) score = Math.min(score, whole - .5);
      else if (run.includes(joined)) score = Math.min(score, .5);
      if (score < Infinity) found.push({ row, score, weight: weight(row), size: name.length });
    }
    return found.sort((a, b) => a.score - b.score || b.weight - a.weight || a.size - b.size).slice(0, limit).map(f => f.row);
  }
  /** Find a recorded list by its normalized text or a known card in any section. */
  function deckSearchMatcher(value, cards, aliases = {}) {
    const q = normalize(value);
    if (!q) return () => true;
    // Only a plus surrounded by whitespace asks for multiple independent terms.
    // Keep the following space to recognize consecutive delimiters; empty terms must not
    // become a match-everything filter. Ordinary card-name punctuation is unchanged.
    const terms = String(value ?? '').split(/\s+\+(?=\s)/);
    if (terms.length > 1) {
      if (terms.some(term => !normalize(term))) return () => false;
      const matches = [...new Set(terms.map(term => term.trim()))].map(term => deckSearchMatcher(term, cards, aliases));
      return deck => matches.every(match => match(deck));
    }
    const matchesCard = cardNameMatcher(value, cards, aliases);
    const ids = new Set([...cards.values()].filter(matchesCard).map(c => c.id));
    return deck => deck.search.includes(q) || ['main', 'extra', 'side'].some(k =>
      [...deck[k].keys()].some(id => ids.has(id)));
  }
  /** Cached, normalized text for literal phrase matching; unavailable text never matches. */
  const cardTextIndex = texts => new Map(Object.entries(texts || {})
    .filter(([, text]) => typeof text === 'string' && text.trim())
    .map(([id, text]) => [+id, normalize(text)]));
  /** Search for every literal phrase, in any order. A standalone plus joins phrases. */
  const cardTextMatcher = value => {
    const terms = String(value ?? '').split(/(?:^|\s+)\+(?=\s|$)/).map(normalize);
    return text => typeof text === 'string' && terms.every(term => term && text.includes(term));
  };
  /** Card search: keep level, Xyz rank and Link rating distinct. */
  const monsterScale = c => /Monster/.test(c.type) && Number.isInteger(c.level)
    ? (/Link/i.test(c.type) ? 'Link' : /Xyz/i.test(c.type) ? 'Rank' : 'Level') + ' ' + c.level : '';
  const EXTRA_DECK = /Fusion|Synchro|XYZ|Link/i;
  /** Card search's card types: [group, name, test]. The first four cover a whole group. */
  const CARD_KINDS = [
    ['', 'Monsters', c => /Monster/.test(c.type) && !EXTRA_DECK.test(c.type)], ['', 'Extra Deck', c => /Monster/.test(c.type) && EXTRA_DECK.test(c.type)],
    ['', 'Spells', c => /Spell/.test(c.type)], ['', 'Traps', c => /Trap/.test(c.type)],
    ...[['Normal', 'Normal Monsters'], ['Ritual', 'Ritual Monsters'], ['Tuner', 'Tuners'], 'Pendulum', 'Flip', 'Gemini', 'Spirit', 'Toon', 'Union'].map(k => [k].flat()).map(([k, name = k]) => ['Monster', name, c => /Monster/.test(c.type) && c.type.includes(k)]),
    ...['Fusion', 'Synchro', 'Xyz', 'Link'].map(k => ['Extra Deck', k, c => /Monster/.test(c.type) && c.type.toLowerCase().includes(k.toLowerCase())]),
    ...['Normal', 'Quick-Play', 'Continuous', 'Equip', 'Field', 'Ritual'].map(k => ['Spell', `${k} Spells`, c => c.type === 'Spell Card' && c.race === k]),
    ...['Normal', 'Continuous', 'Counter'].map(k => ['Trap', `${k} Traps`, c => c.type === 'Trap Card' && c.race === k])
  ];
  /** A recorded stat can be unknown (negative); a missing stat or Link DEF is not a value. */
  const hasMonsterStat = (c, key) => /Monster/.test(c.type) && ['atk', 'def'].includes(key) &&
    !(key === 'def' && /Link/i.test(c.type)) && Number.isInteger(c[key]);
  /** Known printed combat value; unknown values and Link DEF aren't zero. */
  const monsterStat = (c, key) => hasMonsterStat(c, key) && c[key] >= 0 ? String(c[key]) : '';
  const compareMonsterStats = (a, b, key, ascending) => {
    const x = monsterStat(a, key), y = monsterStat(b, key);
    // Unknown values stay at the end in either direction; preserve ties.
    if (!x || !y) return Number(!x) - Number(!y);
    return ascending ? Number(x) - Number(y) : Number(y) - Number(x);
  };
  // Exact values keep their existing links. Numeric thresholds are inclusive
  // and never turn a missing, variable or absent combat stat into zero.
  const matchesMonsterStat = (c, key, filter) => {
    if (!filter) return true;
    const stat = monsterStat(c, key);
    if (stat === '') return false;
    const bound = /^(min|max):([0-9]{1,5})$/.exec(filter);
    return bound ? (bound[1] === 'min' ? Number(stat) >= Number(bound[2]) : Number(stat) <= Number(bound[2])) : stat === filter;
  };
  const matchesMonsterFilters = (c, f) => {
    if (!f.attribute && !f.race && !f.scale && !f.atk && !f.def) return true;
    return /Monster/.test(c.type) && (!f.attribute || c.attribute === f.attribute) &&
      (!f.race || c.race === f.race) && (!f.scale || monsterScale(c) === f.scale) &&
      matchesMonsterStat(c, 'atk', f.atk) && matchesMonsterStat(c, 'def', f.def);
  };
  /** Match only an explicit TCG/OCG restriction value, never infer Unlimited. */
  const matchesCardLimit = (value, limit) => Number.isInteger(limit) && limit >= 0 && limit <= 3 && value === limit;
  /** Released in the OCG but not the TCG. A recorded TCG deck outweighs a catalog that lags behind. */
  const isOcgOnly = (tcg, ocg, tcgDecks) => tcg == null && ocg != null && !tcgDecks;
  /** A points cap searches known Genesys values, not a guess for missing data. */
  const matchesGenesysPoints = (c, points, cap) => !/Link|Pendulum|Token/i.test(c.type) &&
    Number.isInteger(points) && points >= 0 && Number.isInteger(cap) && cap >= 0 && points <= cap;
  /* A deck is {main, extra, side}, each a Map of card id -> copies. */
  const size = part => [...part.values()].reduce((a, b) => a + b, 0);

  function sectionStats(decks, section, nameOf = String) {
    const usable = decks.filter(d => d.main.size), rec = new Map();
    for (const d of usable) for (const [id, n] of d[section]) { if (!rec.has(id)) rec.set(id, []); rec.get(id).push(n); }
    return [...rec].map(([id, counts]) => {
      const freq = {}; counts.forEach(n => freq[n] = (freq[n] || 0) + 1);
      return { id, lists: counts.length, usage: counts.length / usable.length,
        average: counts.reduce((a, b) => a + b, 0) / usable.length,
        typical: +Object.keys(freq).sort((a, b) => freq[b] - freq[a] || a - b)[0],
        support: [1, 2, 3].map(q => counts.filter(n => n >= q).length / usable.length) };
    }).sort((a, b) => b.lists - a.lists || b.average - a.average || cmp(nameOf(a.id), nameOf(b.id)) || a.id - b.id);
  }

  /** An example built from observed lists, not a claim of synergy. cap(id) = copies allowed. */
  function sampleDeck(decks, cap, nameOf) {
    const full = decks.filter(d => { const n = size(d.main); return n >= 40 && n <= 60; });
    if (!full.length) return null;
    const average = full.reduce((a, d) => a + size(d.main), 0) / full.length;
    const used = new Map(), result = { lists: full.length, average, main: new Map(), extra: new Map() };
    const u = id => used.get(id) || 0;
    for (const [section, target] of [['main', Math.floor(average + .5)], ['extra', 15]]) {
      const ranked = sectionStats(full, section, nameOf), got = new Map(); let total = 0;
      const take = (id, n) => { got.set(id, (got.get(id) || 0) + n); used.set(id, u(id) + n); total += n; };
      for (const c of ranked) { const n = Math.min(c.typical, cap(c.id) - u(c.id), target - total); if (n > 0) take(c.id, n); }
      while (total < target) {
        const next = c => c.support[got.get(c.id) || 0] || 0;
        const ok = ranked.filter(c => u(c.id) < cap(c.id) && next(c) > 0); if (!ok.length) break;
        take(ok.reduce((a, b) => (next(b) - next(a) || b.usage - a.usage || b.average - a.average || a.id - b.id) > 0 ? b : a).id, 1);
      }
      for (const c of ranked) if (got.has(c.id)) result[section].set(c.id, got.get(c.id));
    }
    return result;
  }
  /**
   * How many of the lists behind a sample deck play each card, and the common picks it leaves out.
   * Null under 5 lists, where a share says little. shares: section -> Map of id -> 0 to 1.
   * copies: section -> Map of id -> shares of lists with one, two and three copies.
   */
  function cardShares(decks, sample, cap, nameOf, limit = 10) {
    if (!sample || sample.lists < 5) return null;
    const full = decks.filter(d => { const n = size(d.main); return n >= 40 && n <= 60; });
    const stats = Object.fromEntries(['main', 'extra', 'side'].map(k => [k, sectionStats(full, k, nameOf)]));
    const common = rows => rows.filter(c => c.usage >= .2 && cap(c.id) > 0).slice(0, limit);
    return { shares: Object.fromEntries(Object.entries(stats).map(([k, rows]) => [k, new Map(rows.map(c => [c.id, c.usage]))])),
      copies: Object.fromEntries(Object.entries(stats).map(([k, rows]) => [k, new Map(rows.map(c => [c.id, c.support.map((s, i) => s - (c.support[i + 1] || 0))]))])),
      others: common([...stats.main, ...stats.extra].filter(c => !sample.main.has(c.id) && !sample.extra.has(c.id)).sort((a, b) => b.usage - a.usage || cmp(nameOf(a.id), nameOf(b.id)) || a.id - b.id)),
      side: common(stats.side) };
  }
  // A tournament research link holds only its visible filters. No stored
  // workspace or deck data, and a cut must actually exist in this event.
  function eventResultLink(query, cutoff, section) {
    const params = new URLSearchParams();
    if (query.trim()) params.set('q', query.slice(0, 128));
    if (cutoff) params.set('finish', String(cutoff));
    if (section) params.set('section', section);
    return params.toString();
  }
  function readEventResultLink(text, cutoffs, hasCards) {
    const params = new URLSearchParams(text), finish = params.get('finish'), section = params.get('section');
    return {
      query: (params.get('q') || '').slice(0, 128),
      cutoff: cutoffs.find(n => String(n) === finish) || 0,
      section: hasCards && ['all', 'main', 'extra', 'side'].includes(section) ? section : '',
    };
  }
  // Ban-list links contain only the public format, sort and card search.
  function banlistResearchLink(state) {
    const params = new URLSearchParams();
    if (['OCG', 'Genesys'].includes(state.fmt)) params.set('fmt', state.fmt);
    if (['played', 'drops'].includes(state.sort) || state.sort === 'compare' && state.fmt !== 'Genesys') params.set('sort', state.sort);
    if (typeof state.q === 'string' && state.q.trim()) params.set('q', state.q.slice(0, 128));
    return params.toString();
  }
  function readBanlistResearchLink(text) {
    const params = new URLSearchParams(text), rawFormat = params.get('fmt'), rawSort = params.get('sort');
    const fmt = ['TCG', 'OCG', 'Genesys'].includes(rawFormat) ? rawFormat : 'TCG';
    const sort = ['played', 'drops'].includes(rawSort) || rawSort === 'compare' && fmt !== 'Genesys' ? rawSort : '';
    return { fmt, sort, q: (params.get('q') || '').slice(0, 128) };
  }
  // List links carry only public research filters and a bounded result page.
  const listChoices = name => ({
    fmt: ['TCG', 'OCG', 'Genesys', 'All'],
    period: ['all', '30', '90', 'list'],
    ...(name === 'events' ? {kind: ['', ...EVENT_KINDS.map(([key]) => key)]}
      : {sort: ['', 'rising', 'falling', 'new', 'wins', 'price']}),
  });
  const freshList = name => ({fmt: 'TCG', q: '', period: name === 'events' ? 'all' : '30', page: 0,
    ...(name === 'events' ? {kind: ''} : {sort: ''})});
  function researchListLink(name, state) {
    const params = new URLSearchParams(), fresh = freshList(name);
    for (const [key, values] of Object.entries(listChoices(name))) {
      if (values.includes(state[key]) && state[key] !== fresh[key]) params.set(key, state[key]);
    }
    if (typeof state.q === 'string' && state.q.trim()) params.set('q', state.q.slice(0, 128));
    if (Number.isInteger(state.page) && state.page > 0 && state.page < 10000) params.set('page', String(state.page + 1));
    return params.toString();
  }
  function readResearchListLink(name, text) {
    const params = new URLSearchParams(text), state = freshList(name);
    for (const [key, values] of Object.entries(listChoices(name))) {
      if (values.includes(params.get(key))) state[key] = params.get(key);
    }
    state.q = (params.get('q') || '').slice(0, 128);
    const page = params.get('page') || '';
    if (/^[1-9]\d{0,3}$/.test(page) || page === '10000') state.page = +page - 1;
    return state;
  }
  // Market links represent the current report's band and bounded search,
  // not a live price or a particular printing's detail view.
  function marketResearchLink(state) {
    const params = new URLSearchParams();
    if (Number.isInteger(state.band) && state.band > 0 && state.band < 100) params.set('band', String(state.band));
    if (typeof state.query === 'string' && normalize(state.query)) params.set('q', state.query.slice(0, 128));
    return params.toString();
  }
  function readMarketResearchLink(text) {
    const params = new URLSearchParams(text), band = params.get('band') || '';
    return {band: /^[1-9]\d?$/.test(band) ? +band : 0, query: (params.get('q') || '').slice(0, 128)};
  }
  // Share only recorded tournament research settings, never private deck data.
  function cardUsageLink(state, preferred) {
    const params = new URLSearchParams(), lists = state.lists || {};
    if (['30', '90', 'list'].includes(state.period)) params.set('period', state.period);
    if (['main', 'extra', 'side'].includes(state.section)) params.set('section', state.section);
    const page = (key, n) => { if (Number.isInteger(n) && n > 0 && n < 10000) params.set(key, String(n + 1)); };
    page('page', state.page);
    if (Number.isInteger(lists.qty) && lists.qty > 0 && lists.qty <= 999) params.set('qty', String(lists.qty));
    if (lists.open === true) {
      params.set('open', '1');
      if (lists.sort === 'finish') params.set('sort', 'finish');
      if (typeof lists.q === 'string' && lists.q.trim()) params.set('q', lists.q.slice(0, 128));
      page('listPage', lists.page);
    }
    if (params.toString() || state.fmt !== preferred) {
      if (['TCG', 'OCG', 'Genesys'].includes(state.fmt)) params.set('fmt', state.fmt);
    }
    return params.toString();
  }
  function readCardUsageLink(text, preferred) {
    const params = new URLSearchParams(text);
    const choose = (key, values, fallback) => values.includes(params.get(key)) ? params.get(key) : fallback;
    const page = key => /^(?:[1-9]\d{0,3}|10000)$/.test(params.get(key) || '') ? +params.get(key) - 1 : 0;
    const open = params.get('open') === '1', qty = params.get('qty') || '';
    return {
      fmt: choose('fmt', ['TCG', 'OCG', 'Genesys'], preferred),
      period: choose('period', ['all', '30', '90', 'list'], 'all'),
      section: choose('section', ['all', 'main', 'extra', 'side'], 'all'),
      page: page('page'),
      lists: { open, qty: /^[1-9]\d{0,2}$/.test(qty) ? +qty : null, page: open ? page('listPage') : 0,
        sort: open && params.get('sort') === 'finish' ? 'finish' : 'recent',
        q: open ? (params.get('q') || '').slice(0, 128) : '' },
    };
  }
  // A deck-type research link contains only its displayed view and filters.
  // Page numbers in the link are one-based, bounded, and clamped to the results.
  function typeResearchLink(state) {
    const params = new URLSearchParams();
    if (['copies', 'searches', 'price'].includes(state.view)) params.set('view', state.view);
    if (['30', '90', 'list'].includes(state.period)) params.set('period', state.period);
    if (['wins', 'price'].includes(state.sort)) params.set('sort', state.sort);
    if (typeof state.q === 'string' && state.q.trim()) params.set('q', state.q.slice(0, 128));
    if (FINISHES.some(([, f]) => f === state.finish)) params.set('finish', state.finish);
    if (state.legal === true) params.set('legal', '1');
    if (Number.isInteger(state.page) && state.page > 0 && state.page < 10000) params.set('page', String(state.page + 1));
    return params.toString();
  }
  function readTypeResearchLink(text, choices) {
    const params = new URLSearchParams(text);
    const choose = (key, fallback) => choices[key]?.includes(params.get(key)) ? params.get(key) : fallback;
    const page = params.get('page');
    return {
      view: choose('view', 'cards'),
      period: choose('period', 'all'),
      sort: choose('sort', ''),
      q: choices.query ? (params.get('q') || '').slice(0, 128) : '',
      finish: choose('finish', ''),
      legal: !!choices.legal && params.get('legal') === '1',
      page: /^[1-9]\d{0,3}$/.test(page || '') || page === '10000' ? +page - 1 : 0,
    };
  }
  /**
   * Cards a deck type's newest lists play together or not at all: three or more in the Main or Extra Deck, where
   * every pair shares at least three quarters of its lists. Takes lists newest first. Cards nearly every list
   * plays are the deck itself, and cards a few play prove little. Null under 10 full lists.
   */
  function cardSets(decks, allowed, nameOf, { least = 10, most = 50, min = .15, max = .75, overlap = .75, limit = 4 } = {}) {
    const full = decks.filter(d => { const n = size(d.main); return n >= 40 && n <= 60; }).slice(0, most), seen = new Map();
    if (full.length < least) return null;
    full.forEach((d, i) => { for (const part of [d.main, d.extra]) for (const [id, n] of part) { if (!seen.has(id)) seen.set(id, new Map()); seen.get(id).set(i, (seen.get(id).get(i) || 0) + n); } });
    const near = (a, b) => { const both = [...a.keys()].filter(i => b.has(i)).length; return both / (a.size + b.size - both) >= overlap; };
    const cards = [...seen].filter(([id, lists]) => allowed(id) && lists.size >= 4 && lists.size >= full.length * min && lists.size <= full.length * max)
      .sort((a, b) => b[1].size - a[1].size || cmp(nameOf(a[0]), nameOf(b[0])) || a[0] - b[0]), sets = [];
    for (const card of cards) { const set = sets.find(s => s.every(c => near(c[1], card[1]))); if (set) set.push(card); else sets.push([card]); }
    const usual = lists => { const freq = new Map(); for (const n of lists.values()) freq.set(n, (freq.get(n) || 0) + 1); return [...freq].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0][0]; };
    return { lists: full.length, sets: sets.filter(s => s.length > 2).map(s => ({ cards: s.map(([id, lists]) => ({ id, typical: usual(lists) })), used: full.filter((_, i) => s.every(c => c[1].has(i))).length }))
      .sort((a, b) => b.used - a.used || b.cards.length - a.cards.length).slice(0, limit) };
  }
  // Use the same 40–60 card Main Deck denominator for key cards and comparisons.
  const fullTypeLists = decks => decks.filter(d => { const n = size(d.main); return n >= 40 && n <= 60; });
  /**
   * The Main and Extra Deck cards at least half of a deck type's lists play. Null under 5 full lists.
   */
  function keyCards(decks) {
    const full = fullTypeLists(decks), seen = new Map();
    if (full.length < 5) return null;
    for (const d of full) for (const id of new Set([...d.main.keys(), ...d.extra.keys()])) seen.set(id, (seen.get(id) || 0) + 1);
    return new Set([...seen].filter(([, n]) => n >= full.length / 2).map(([id]) => id));
  }
  /**
   * Deck types that share the most key cards with this one: at least 5, and 40% of theirs.
   * keys: name -> keyCards. Cards that are key in a fifth of the types are staples and don't count.
   */
  function similarDecks(keys, name, { least = 5, share = .4, staple = .2, limit = 4 } = {}) {
    const mine = keys.get(name), types = new Map(); if (!mine) return [];
    for (const cards of keys.values()) for (const id of cards) types.set(id, (types.get(id) || 0) + 1);
    const own = id => types.get(id) < Math.max(3, keys.size * staple);
    return [...keys].filter(([other]) => other !== name).map(([other, cards]) => {
      const theirs = [...cards].filter(own);
      return { name: other, shared: theirs.filter(id => mine.has(id)).length, of: theirs.length };
    }).filter(r => r.shared >= least && r.shared >= r.of * share)
      .sort((a, b) => b.shared / b.of - a.shared / a.of || b.shared - a.shared || cmp(a.name, b.name)).slice(0, limit);
  }
  /**
   * Two deck types' key cards: the ones both play, then the ones only key in one. Each has its share of
   * full lists in a and b, Main and Extra Deck. Null when either has under 5 full lists.
   */
  function compareTypes(a, b, nameOf = String) {
    const keys = [keyCards(a), keyCards(b)]; if (!keys[0] || !keys[1]) return null;
    const share = [a, b].map(decks => {
      const full = fullTypeLists(decks);
      return id => full.filter(d => d.main.has(id) || d.extra.has(id)).length / full.length;
    });
    const rows = [...new Set([...keys[0], ...keys[1]])].map(id => ({ id, a: share[0](id), b: share[1](id) }));
    const pick = (test, by) => rows.filter(r => test(keys[0].has(r.id), keys[1].has(r.id))).sort((x, y) => by(y) - by(x) || cmp(nameOf(x.id), nameOf(y.id)) || x.id - y.id);
    return { both: pick((x, y) => x && y, r => r.a + r.b), onlyA: pick((x, y) => x && !y, r => r.a - r.b), onlyB: pick((x, y) => !x && y, r => r.b - r.a) };
  }
  // Comparison links keep the date window, while legacy links still mean all recorded lists.
  const comparePeriods = ['all', '30', '90', 'list'];
  function compareTypeLink(format, a, b, period = 'all') {
    const suffix = period !== 'all' && comparePeriods.includes(period) ? `?period=${period}` : '';
    return `${format}/${encodeURIComponent(a)}|${encodeURIComponent(b)}${suffix}`;
  }
  function readCompareTypeLink(text) {
    const i = text.indexOf('/'); if (i < 0) return null;
    const format = text.slice(0, i), rest = text.slice(i + 1), q = rest.indexOf('?');
    const pair = q < 0 ? rest : rest.slice(0, q);
    // Older links (including the portfolio example) encoded the separator too.
    // Prefer a literal separator so encoded pipes within canonical names stay intact.
    const encoded = pair.includes('|') ? pair.split('|') : pair.split(/%7c/i);
    if (encoded.length !== 2) return null;
    let names; try { names = encoded.map(decodeURIComponent); } catch (_) { return null; }
    const period = new URLSearchParams(q < 0 ? '' : rest.slice(q + 1)).get('period');
    return { format, names, period: comparePeriods.includes(period) ? period : 'all' };
  }
  // A card search as a link: only what differs from a fresh search, so links stay short.
  const FRESH_SEARCH = { fmt: 'TCG', q: '', searchIn: 'Name', kind: 'All cards', sort: 'Most played', section: 'all', attribute: '', race: '', scale: '', atk: '', def: '', limit: '', pointsCap: '' };
  function cardSearchLink(search) {
    const unused = search.fmt === 'Genesys' ? 'limit' : 'pointsCap', params = new URLSearchParams();
    for (const [key, fresh] of Object.entries(FRESH_SEARCH)) { const value = search[key] ?? fresh; if (value !== fresh && key !== unused) params.set(key, value); }
    return params.toString();
  }
  /** The search a link asks for, or null when it asks for nothing. `choices` lists what each filter accepts; anything else is dropped. */
  function readCardSearch(text, choices) {
    const found = {};
    for (const [key, value] of new URLSearchParams(text)) {
      if (key === 'q') found.q = value.slice(0, 128);
      else if (Object.hasOwn(FRESH_SEARCH, key) && choices[key]?.includes(value)) found[key] = value;
    }
    return Object.keys(found).length ? { ...FRESH_SEARCH, ...found } : null;
  }
  /**
   * Cards a deck type's newest lists play much more or less than the same number of lists before them.
   * Takes lists newest first and counts any section. Null when there are too few lists to compare.
   */
  function cardChanges(decks, nameOf, { least = 10, most = 20, change = .2, limit = 5 } = {}) {
    const lists = Math.min(most, Math.floor(decks.length / 2));
    if (lists < least) return null;
    const share = part => {
      const seen = new Map();
      for (const d of part) for (const id of new Set([d.main, d.extra, d.side].flatMap(m => [...m.keys()]))) seen.set(id, (seen.get(id) || 0) + 1);
      return id => (seen.get(id) || 0) / lists;
    };
    const recent = decks.slice(0, lists), earlier = decks.slice(lists, lists * 2), after = share(recent), before = share(earlier);
    const ids = new Set([...recent, ...earlier].flatMap(d => [d.main, d.extra, d.side].flatMap(m => [...m.keys()])));
    const rows = [...ids].map(id => ({ id, before: before(id), after: after(id) })).filter(r => Math.abs(r.after - r.before) >= change - 1e-9)
      .sort((a, b) => Math.abs(b.after - b.before) - Math.abs(a.after - a.before) || cmp(nameOf(a.id), nameOf(b.id)) || a.id - b.id);
    return { lists, more: rows.filter(r => r.after > r.before).slice(0, limit), less: rows.filter(r => r.after < r.before).slice(0, limit) };
  }
  /**
   * Main Deck cards few of a deck type's lists play, two or three copies at a time, in a list that made the Top 4.
   * Takes lists newest first. Each card comes once, with its best finish. Empty when there are too few lists to call a card rare.
   */
  function rarePicks(decks, nameOf, { least = 20, share = .05, top = 4, copies = 2, limit = 5 } = {}) {
    if (decks.length < least) return [];
    const seen = new Map(), best = new Map();
    for (const d of decks) for (const id of new Set([d.main, d.extra, d.side].flatMap(m => [...m.keys()]))) seen.set(id, (seen.get(id) || 0) + 1);
    for (const deck of decks) {
      const place = recordedPlace(deck.placement); if (place > top) continue;
      for (const [id, n] of deck.main) if (n >= copies && seen.get(id) / decks.length <= share && !(best.get(id)?.place <= place)) best.set(id, { id, copies: n, place, lists: seen.get(id), deck });
    }
    return [...best.values()].sort((a, b) => a.place - b.place || decks.indexOf(a.deck) - decks.indexOf(b.deck) || cmp(nameOf(a.id), nameOf(b.id)) || a.id - b.id).slice(0, limit);
  }
  // Keep each original exported ID, including catalog-verified artwork aliases.
  // YDK stores one numeric code per copy under #main, #extra and !side.
  // https://github.com/edo9300/edopro/blob/master/gframe/deck_manager.cpp
  function formatYdk(parts, known, aliases = {}) {
    const error = reason => ({ text: null, reason });
    const codeOK = n => Number.isSafeInteger(n) && n > 0 && n <= 0xffffffff;
    if (!Array.isArray(parts) || parts.length !== 3 || !parts.every(p => Array.isArray(p) && p.length % 2 === 0) || !parts[0].length)
      return error('Incomplete deck data');
    const lines = ['#created by Deck Lab'];
    let total = 0;
    for (const [section, label] of ['#main', '#extra', '!side'].entries()) {
      lines.push(label);
      const raw = parts[section];
      for (let i = 0; i < raw.length; i += 2) {
        const [id, qty] = [raw[i], raw[i + 1]];
        const canonical = Object.prototype.hasOwnProperty.call(aliases, id) ? aliases[id] : null;
        if (!codeOK(id) || !(known.has(id) || codeOK(canonical) && known.has(canonical)))
          return error('Unverified card ID');
        // The upper bound prevents malformed data from producing an unbounded file.
        // This exports recorded lists, not a check against today's deck legality.
        if (!Number.isSafeInteger(qty) || qty < 1 || total + qty > 1000)
          return error('Invalid card quantity');
        total += qty;
        for (let n = 0; n < qty; n++) lines.push(String(id));
      }
    }
    return { text: lines.join('\n') + '\n', reason: null };
  }

  function ydkFilename(archetype, player, id) {
    const slug = normalize([archetype, player].join(' ')).replace(/ /g, '-').slice(0, 100).replace(/-+$/, '');
    const suffix = Number.isSafeInteger(id) && id > 0 ? '-' + id : '';
    return 'deck-' + (slug || 'list') + suffix + '.ydk';
  }
  // A recorded comparison requires complete sections and verified source IDs/quantities,
  // not legality under the current ban or point list.
  const completeRecordedDeck = (d, verified) => size(d.main) >= 40 && size(d.main) <= 60 &&
    size(d.extra) <= 15 && size(d.side) <= 15 && verified(d);
  /** Compare recorded sections with prior 90-day peers, not current legality or advice. */
  function compareDecks(target, decks, eventOf, verified, nameOf = String) {
    const day = d => Date.parse(d + 'T00:00:00Z');
    const complete = d => completeRecordedDeck(d, verified);
    const event = eventOf(target), selected = day(event.date);
    if (!target.archetype || target.archetype === 'Unknown' || !Number.isFinite(selected) || !complete(target))
      return { reason: 'A complete, verified deck and archetype are needed.' };
    const peers = decks.filter(d => {
      const e = eventOf(d), age = selected - day(e.date);
      return d.id !== target.id && d.archetype === target.archetype && e.format === event.format &&
        age >= 0 && age < 90 * 86400000 && complete(d);
    });
    if (peers.length < 3) return { reason: 'Fewer than 3 comparable decks in the prior 90 days.', count: peers.length };
    const missing = [], uncommon = [], sections = ['main', 'extra', 'side'];
    for (const section of sections) {
      const stats = sectionStats(peers, section, nameOf);
      const byId = new Map(stats.map(s => [s.id, s]));
      for (const s of stats) {
        if (!target[section].has(s.id) && s.lists * 5 >= peers.length * 3)
          missing.push({ id: s.id, section, lists: s.lists, typical: s.typical });
      }
      for (const [id, copies] of target[section]) {
        const s = byId.get(id);
        const lists = s?.lists || 0;
        if (lists * 5 <= peers.length)
          uncommon.push({ id, section, lists, copies, typical: s?.typical || null });
      }
    }
    const ties = (a, b) => sections.indexOf(a.section) - sections.indexOf(b.section) ||
      cmp(nameOf(a.id), nameOf(b.id)) || a.id - b.id;
    const dates = peers.map(d => eventOf(d).date).sort();
    return { count: peers.length, first: dates[0], last: dates[dates.length - 1],
      missing: missing.sort((a, b) => b.lists - a.lists || ties(a, b)).slice(0, 6),
      uncommon: uncommon.sort((a, b) => a.lists - b.lists || ties(a, b)).slice(0, 6) };
  }
  /** Historical share of recorded tournament decklists, by format and 30-day window. */
  function deckTrends(decks, eventOf, latest, format, limit = 5) {
    const end = Date.parse(latest + 'T00:00:00Z'), DAY = 86400000;
    if (!['TCG', 'OCG', 'Genesys'].includes(format)) return { reason: 'Choose one format to compare.' };
    if (!Number.isFinite(end)) return { reason: 'No recorded tournament dates.' };
    const iso = d => new Date(d).toISOString().slice(0, 10);
    const recent = { start: iso(end - 29 * DAY), end: iso(end), total: 0 };
    const prior = { start: iso(end - 59 * DAY), end: iso(end - 30 * DAY), total: 0 };
    const totals = new Map();
    for (const d of decks) {
      const event = eventOf(d);
      if (event.format !== format) continue;
      const age = end - Date.parse(event.date + 'T00:00:00Z');
      if (!(age >= 0 && age < 60 * DAY)) continue;
      const isRecent = age < 30 * DAY;
      (isRecent ? recent : prior).total++;
      // Keep unknown archetypes in the denominator so named shares represent all recorded lists.
      if (!d.archetype || d.archetype === 'Unknown') continue;
      if (!totals.has(d.archetype)) totals.set(d.archetype, { archetype: d.archetype, before: 0, after: 0 });
      totals.get(d.archetype)[isRecent ? 'after' : 'before']++;
    }
    if (recent.total < 10 || prior.total < 10)
      return { recent, prior, reason: 'At least 10 recorded decks in each period are needed.' };
    const rows = [...totals.values()].filter(r => r.before + r.after >= 3).map(r => {
      const beforeShare = 100 * r.before / prior.total, afterShare = 100 * r.after / recent.total;
      return { ...r, beforeShare, afterShare, change: afterShare - beforeShare };
    });
    const ties = (a, b) => cmp(a.archetype, b.archetype);
    return { recent, prior,
      rising: rows.filter(r => r.change > 1e-9).sort((a,b) => b.change - a.change || ties(a,b)).slice(0,limit),
      falling: rows.filter(r => r.change < -1e-9).sort((a,b) => a.change - b.change || ties(a,b)).slice(0,limit) };
  }
  /** Each card's share of a format's decks over the last 30 days and the 30 before. Null when either has too few. */
  function cardTrends(decks, eventOf, latest, format, section = 'all') {
    const end = Date.parse(latest + 'T00:00:00Z'), DAY = 86400000, totals = [0, 0], cards = new Map();
    for (const d of decks) {
      const event = eventOf(d), age = (end - Date.parse(event.date + 'T00:00:00Z')) / DAY;
      if (event.format !== format || !(age >= 0 && age < 60)) continue;
      const when = age < 30 ? 1 : 0; totals[when]++;
      for (const id of cardsIn(d, section).keys()) {
        if (!cards.has(id)) cards.set(id, [0, 0]);
        cards.get(id)[when]++;
      }
    }
    if (Math.min(...totals) < 10) return null;
    // Under a point is noise, and so is a card in one or two decks.
    return new Map([...cards].filter(([, n]) => n[0] + n[1] >= 3).map(([id, n]) => {
      const before = n[0] / totals[0], after = n[1] / totals[1];
      return [id, { before, after, change: after - before }];
    }).filter(([, t]) => Math.abs(t.change) >= .01));
  }
  /** A format's recorded decks in equal windows around the effective date. */
  function aroundList(decks, eventOf, effective, format, days) {
    const start = Date.parse(effective + 'T00:00:00Z'), sides = [[], []];
    if (!Number.isFinite(start)) return null;
    for (const d of decks) {
      const event = eventOf(d), day = (Date.parse(event.date + 'T00:00:00Z') - start) / 86400000;
      if (event.format === format && day >= -days && day < days) sides[day < 0 ? 0 : 1].push(d);
    }
    return sides;
  }
  /** Counts include unnamed decks and remain available when one window has too few to compare. */
  function listSampleCounts(decks, eventOf, effective, format, days = 60) {
    const sides = aroundList(decks, eventOf, effective, format, days);
    return sides ? { before: sides[0].length, after: sides[1].length } : null;
  }
  /** Compare two explicit restriction vectors, not a catalog's implied card pool.
   * A null counterpart means no entry in that list, never confirmed unlimited.
   */
  function restrictionDifferences(list, other) {
    const valid = m => m instanceof Map && m.size > 0 && [...m].every(([id, n]) =>
      Number.isSafeInteger(id) && id > 0 && [0, 1, 2].includes(n));
    if (!valid(list) || !valid(other)) return null;
    const ids = new Set([...list.keys(), ...other.keys()]);
    return new Map([...ids].flatMap(id => {
      const current = list.get(id) ?? null, opposite = other.get(id) ?? null;
      return opposite === current ? [] : [[id, opposite]];
    }));
  }
  /** Deck types whose share moved by 2 points or more once a list began, biggest move first. Unnamed decks count in the total. */
  function listMoves(decks, eventOf, effective, format, limit = 5, days = 60) {
    const sides = aroundList(decks, eventOf, effective, format, days); if (!sides || Math.min(...sides.map(side => side.length)) < 10) return null;
    const types = new Map();
    sides.forEach((side, i) => side.forEach(({ archetype }) => {
      if (!archetype || archetype === 'Unknown') return;
      if (!types.has(archetype)) types.set(archetype, [0, 0]);
      types.get(archetype)[i]++;
    }));
    // One or two decks can be 2 points of a small format.
    const rows = [...types].filter(([, n]) => n[0] + n[1] >= 3).map(([archetype, n]) => ({ archetype, before: n[0] / sides[0].length, after: n[1] / sides[1].length }));
    const moved = way => rows.map(r => ({ r, by: way * (r.after - r.before) })).filter(m => m.by >= .02)
      .sort((a, b) => b.by - a.by || cmp(a.r.archetype, b.r.archetype)).slice(0, limit).map(m => m.r);
    return { less: moved(-1), more: moved(1) };
  }
  /** Listed cards whose share of a format's decks fell most, `days` before its list began against `days` from then. Null when either side has too few decks. */
  function listDrops(decks, eventOf, effective, format, listed, days = 60) {
    const sides = aroundList(decks, eventOf, effective, format, days); if (!sides || Math.min(...sides.map(side => side.length)) < 10) return null;
    const [was, now] = sides.map(side => mostPlayed(side)), share = (use, id) => (use.seen.get(id) || 0) / use.total;
    // Small falls happen without a list.
    return was.ranked.filter(([id]) => listed.has(id)).map(([id]) => ({ id, before: share(was, id), after: share(now, id) }))
      .filter(c => c.before - c.after >= .05).sort((a, b) => (b.before - b.after) - (a.before - a.after) || a.id - b.id);
  }
  /** Share of a format's recorded decks that match, for each of the last months. Too few decks to say: null. */
  function useByMonth(decks, eventOf, latest, format, matches, months = 6) {
    const [year, month] = String(latest).split('-').map(Number), rows = new Map();
    if (!year || !month) return [];
    for (let i = months - 1; i >= 0; i--) {
      const at = new Date(Date.UTC(year, month - 1 - i, 1)).toISOString().slice(0, 7);
      rows.set(at, { month: at, used: 0, total: 0 });
    }
    for (const d of decks) {
      const event = eventOf(d), row = event.format === format && event.date <= latest && rows.get(event.date.slice(0, 7));
      if (row) { row.total++; if (matches(d)) row.used++; }
    }
    return [...rows.values()].map(r => ({ ...r, share: r.total < 10 ? null : r.used / r.total }));
  }
  /** A format's most played deck types over the last months, each with its share by month. Empty when most months have too few decks. */
  function topByMonth(decks, eventOf, latest, format, limit = 5, months = 6) {
    const all = useByMonth(decks, eventOf, latest, format, () => true, months);
    if (all.filter(m => m.share != null).length < 3) return [];
    const used = new Map(), first = all[0].month;
    for (const d of decks) {
      const event = eventOf(d);
      if (event.format === format && event.date <= latest && event.date.slice(0, 7) >= first && d.archetype && d.archetype !== 'Unknown') used.set(d.archetype, (used.get(d.archetype) || 0) + 1);
    }
    return [...used].filter(([, n]) => n >= 3).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, limit)
      .map(([archetype, n]) => ({ archetype, used: n, months: useByMonth(decks, eventOf, latest, format, d => d.archetype === archetype, months) }));
  }
  /** Each format's most played deck types and their share of its decks. Unnamed decks count in the total. A format with fewer than 10 decks is left out. */
  function topByFormat(decks, eventOf, since, latest, limit = 5) {
    return ['TCG', 'OCG', 'Genesys'].flatMap(format => {
      const used = new Map(); let total = 0;
      for (const d of decks) {
        const event = eventOf(d);
        if (event.format !== format || event.date < since || event.date > latest) continue;
        total++;
        if (d.archetype && d.archetype !== 'Unknown') used.set(d.archetype, (used.get(d.archetype) || 0) + 1);
      }
      const top = [...used].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, limit).map(([archetype, n]) => ({ archetype, used: n, share: n / total }));
      return total < 10 || !top.length ? [] : [{ format, total, top }];
    });
  }
  /** Banlist order comes from the provider's actual type, never the card name. */
  function listTypeRank(type) {
    const t = String(type || '');
    if (/\bSpell Card\b/i.test(t)) return 0;
    if (/\bTrap Card\b/i.test(t)) return 1;
    if (/\bMonster\b/i.test(t)) {
      if (/\bFusion\b/i.test(t)) return 3;
      if (/\bSynchro\b/i.test(t)) return 4;
      if (/\bXyz\b/i.test(t)) return 5;
      if (/\bLink\b/i.test(t)) return 6;
      return 2; // Normal, Effect, Ritual, Main-Deck Pendulum, etc.
    }
    return 7; // Keep any genuinely unknown card visible at the end.
  }
  /** Read a pasted deck: a .ydk file, a ydke:// link or a list of card names. cards: id -> {name, type}. */
  const EXTRA_TYPE = /Fusion|Synchro|XYZ|Link/i;
  function parseDeck(text, cards, aliases = {}, byName = new Map(), limit = 20000) {
    const deck = { main: new Map(), extra: new Map(), side: new Map(), images: new Map(), unknown: [], rawParts: [[], [], []] };
    const add = (section, id, n = 1, raw = id) => {
      deck[section].set(id, (deck[section].get(id) || 0) + n);
      // Keep each verified input code and its position; canonical maps combine
      // aliases for analysis, not for downloads.
      deck.rawParts[['main', 'extra', 'side'].indexOf(section)].push(raw, n);
    };
    const code = (section, raw) => {
      const id = cards.has(raw) ? raw : Object.prototype.hasOwnProperty.call(aliases, raw) ? aliases[raw] : null;
      if (id == null || !cards.has(id)) return deck.unknown.push('Card #' + raw);
      if (id !== raw) deck.images.set(id, raw);
      add(section, id, 1, raw);
    };
    text = String(text ?? '').trim();
    if (text.length > limit) { deck.unknown.push('Deck text is too long'); return deck; }
    if (/^ydke:\/\//i.test(text)) {
      const parts = text.slice(7).split('!');
      if (parts.length !== 4 || parts[3] !== '') { deck.unknown.push('Malformed deck link'); return deck; }
      parts.slice(0, 3).forEach((part, i) => {
        let bytes; try { bytes = atob(part); } catch (_) { deck.unknown.push('Part of the link'); return; }
        if (bytes.length % 4) { deck.unknown.push('Part of the link'); return; }
        for (let k = 0; k < bytes.length; k += 4) code(['main', 'extra', 'side'][i], [0, 1, 2, 3].reduce((n, j) => n + bytes.charCodeAt(k + j) * 256 ** j, 0));
      });
      return deck;
    }
    const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    let section = 'main';
    if (/^[#!](?:main|extra|side)\b/im.test(text) || lines.length && lines.every(l => /^([#!].*|\d{1,10})$/.test(l))) {
      for (const l of lines) {
        const mark = l.match(/^[#!](main|extra|side)$/i);
        if (mark) section = mark[1].toLowerCase();
        else if (/^\d+$/.test(l)) code(section, +l);
        else if (!/^#created by(?:\s|$)/i.test(l)) deck.unknown.push(l.slice(0, 80));
      }
      return deck;
    }
    const find = name => byName.get(normalize(name));
    for (const l of lines) {
      const head = l.match(/^(main|extra|side|monsters?|spells?|traps?)(\s+(deck|cards?))?\s*:?\s*(\(?\d+\)?)?\s*:?$/i);
      if (head) { section = /^side/i.test(head[1]) ? 'side' : 'main'; continue; }
      let id = find(l), n = 1;
      if (id == null) {
        const m = l.match(/^(\d{1,2})\s*x?\s+(.+)$/i) || l.match(/^(.+?)\s+x\s*(\d{1,2})$/i)?.map((v, i, a) => i ? a[3 - i] : v);
        if (m) { id = find(m[2]); n = +m[1]; }
      }
      if (id == null || n < 1) deck.unknown.push(l.slice(0, 80));
      else add(section === 'main' && EXTRA_TYPE.test(cards.get(id).type) ? 'extra' : section, id, n);
    }
    return deck;
  }
  function formatParsedDeck(deck, known, aliases = {}) {
    if (!deck || !Array.isArray(deck.unknown) || deck.unknown.length)
      return { text: null, reason: 'Incomplete deck data' };
    return formatYdk(deck.rawParts, known, aliases);
  }
  const FOLLOWS = 24;
  /** Deck types the visitor follows, newest first: `key` is "TCG/Branded", `seen` the newest deck id they've had on screen. */
  function readFollows(raw) {
    let rows; try { rows = JSON.parse(raw); } catch (_) {}
    const keys = new Set();
    return (Array.isArray(rows) ? rows : []).filter(f => f && typeof f.key === 'string' && f.key.length <= 128 && /^(TCG|OCG|Genesys)\/./.test(f.key)
      && Number.isSafeInteger(f.seen) && f.seen >= 0 && !keys.has(f.key) && keys.add(f.key)).slice(0, FOLLOWS).map(({ key, seen }) => ({ key, seen }));
  }
  /** Follow a deck type, or stop. */
  const toggleFollow = (follows, key, seen) => follows.some(f => f.key === key) ? follows.filter(f => f.key !== key) : [{ key, seen }, ...follows].slice(0, FOLLOWS);
  const newestId = decks => decks.reduce((most, d) => Math.max(most, d.id), 0);
  const deckSections = ['main', 'extra', 'side'];
  /**
   * Checks supported by the saved deck/card data. status(id): copies allowed, or Genesys points; null = unknown.
   * Card-specific diagnostics include the recorded limit or expected section.
   */
  function deckProblems(deck, cards, status, format) {
    const out = [], unsure = [], total = new Map(), main = size(deck.main);
    if (main < 40 || main > 60) out.push({ text: `Main Deck has ${main} cards. It needs 40 to 60.` });
    for (const [key, label] of [['extra', 'Extra'], ['side', 'Side']])
      if (size(deck[key]) > 15) out.push({ text: `${label} Deck has ${size(deck[key])} cards. The limit is 15.` });
    for (const key of ['main', 'extra']) for (const id of deck[key].keys()) {
      const t = cards.get(id).type;
      // The recorded type doesn't always say Fusion (some Toon monsters), so other monsters pass in the Extra Deck.
      if (key === 'extra' ? !/Monster/.test(t) : /Monster/.test(t) && EXTRA_TYPE.test(t))
        out.push({ id, text: `belongs in the ${key === 'extra' ? 'Main' : 'Extra'} Deck`, to: key === 'extra' ? 'main' : 'extra' });
    }
    for (const part of [deck.main, deck.extra, deck.side]) for (const [id, n] of part) total.set(id, (total.get(id) || 0) + n);
    let points = 0;
    for (const [id, n] of total) {
      const s = status(id), t = cards.get(id).type;
      if (/Token|Skill/.test(t) || format === 'Genesys' && /Link|Pendulum/.test(t)) { out.push({ id, text: `not allowed in ${format}`, max: 0 }); continue; }
      // New cards can reach tournaments before the saved card data lists them.
      if (s == null) { unsure.push(id); if (n > 3) out.push({ id, text: `${n} copies, limit 3`, max: 3 }); continue; }
      if (format === 'Genesys') points += s * n;
      const cap = format === 'Genesys' ? 3 : s;
      if (n > cap) out.push({ id, text: cap ? `${n} copies, limit ${cap}` : 'Forbidden', max: cap });
    }
    if (points > 100) out.unshift({ text: `${points} points. The usual limit is 100.` });
    return { problems: out, unsure, points };
  }
  /** Tournament lists sharing the most Main and Extra Deck copies. */
  function closestDecks(deck, decks, limit = 4) {
    const own = size(deck.main) + size(deck.extra), found = [];
    if (own < 20) return found;
    for (const d of decks) {
      let same = 0;
      for (const key of ['main', 'extra']) for (const [id, n] of deck[key]) same += Math.min(n, d[key].get(id) || 0);
      const share = same / Math.max(own, size(d.main) + size(d.extra));
      if (share >= .25) found.push({ deck: d, share });
    }
    return found.sort((a, b) => b.share - a.share || b.deck.id - a.deck.id).slice(0, limit);
  }
  /** Main and Extra Deck copies that only one of two lists has. */
  function deckDiff(a, b) {
    const only = (x, y) => {
      const out = new Map();
      for (const key of ['main', 'extra']) for (const [id, n] of x[key]) { const more = n - (y[key].get(id) || 0); if (more > 0) out.set(id, more); }
      return out;
    };
    return { mine: only(a, b), theirs: only(b, a) };
  }
  /** Compare card copies separately for each section; a side move is two differences. */
  function sectionDiff(mine, other) {
    const only = (a, b) => new Map([...a].map(([id, n]) => [id, n - (b.get(id) || 0)]).filter(([, n]) => n > 0));
    return deckSections.map(section => ({ section, mine: only(mine[section], other[section]), theirs: only(other[section], mine[section]) }));
  }
  /** Probability of at least one copy when drawing without replacement. */
  function openingChance(total, copies, draws) {
    if (![total, copies, draws].every(Number.isSafeInteger) ||
        total < 0 || copies < 0 || copies > total || draws < 0 || draws > total) return null;
    if (!copies || !draws) return 0;
    if (draws > total - copies) return 1;
    let miss = 1;
    for (let i = 0; i < draws; i++) miss *= (total - copies - i) / (total - i);
    return 1 - miss;
  }
  /** Every copy in a deck section as one shuffled pile of card ids. Each order is equally likely. */
  function shuffled(part, random = Math.random) {
    const pile = [...part].flatMap(([id, n]) => Array(n).fill(id));
    for (let i = pile.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [pile[i], pile[j]] = [pile[j], pile[i]]; }
    return pile;
  }
  /** Copies of each card in one section of a deck, or in the whole deck. */
  function cardsIn(d, section = 'all') {
    if (section !== 'all') return d[section];
    const copies = new Map(d.main);
    for (const part of [d.extra, d.side]) for (const [id, n] of part) copies.set(id, (copies.get(id) || 0) + n);
    return copies;
  }
  /** How many decks play each card in that section, most played first. Copies break ties. */
  function mostPlayed(decks, section = 'all') {
    const seen = new Map(), copies = new Map();
    for (const d of decks) for (const [id, n] of cardsIn(d, section)) {
      seen.set(id, (seen.get(id) || 0) + 1);
      copies.set(id, (copies.get(id) || 0) + n);
    }
    return { total: decks.length, seen, ranked: [...seen].sort((a, b) => b[1] - a[1] || copies.get(b[0]) - copies.get(a[0]) || a[0] - b[0]) };
  }
  /** Exact dated cohort within one format, including both calendar boundaries. */
  function recordedPeriod(decks, eventOf, format, days = 0) {
    const DAY = 86400000, iso = ms => new Date(ms).toISOString().slice(0, 10);
    const dated = []; let earliest = Infinity, latest = -Infinity;
    for (const d of decks) {
      const event = eventOf(d);
      if (!event || (format !== 'All' && event.format !== format)) continue;
      const day = Date.parse(event.date + 'T00:00:00Z');
      if (!Number.isFinite(day) || iso(day) !== event.date) continue;
      dated.push([day, d]); earliest = Math.min(earliest, day); latest = Math.max(latest, day);
    }
    if (!dated.length) return null;
    const start = Number.isInteger(days) && days > 0 ? latest - (days - 1) * DAY : earliest;
    return { start: iso(start), end: iso(latest), decks: dated.filter(([day]) => day >= start).map(([, d]) => d) };
  }
  /** Exact 30-day debut window plus the older dated lists needed to establish first appearance. */
  function recordedDebutPeriod(decks, eventOf, format) {
    const history = recordedPeriod(decks, eventOf, format);
    const recent = history && recordedPeriod(history.decks, eventOf, format, 30);
    return recent ? { ...recent, history: history.decks } : null;
  }
  /** Most played in the latest 30 recorded calendar days of this format, counting each list once. */
  function recentMostPlayed(decks, eventOf, format, section = 'all') {
    const sample = recordedPeriod(decks, eventOf, format, 30);
    return sample && { start: sample.start, end: sample.end, ...mostPlayed(sample.decks, section) };
  }
  /** How many different deck types play each card, so one popular deck can't make a card look like a staple. Unnamed decks don't count. */
  function deckTypesPlaying(decks, section = 'all') {
    const types = new Map();
    for (const d of decks) if (d.archetype && d.archetype !== 'Unknown') for (const [id] of cardsIn(d, section)) {
      if (!types.has(id)) types.set(id, new Set());
      types.get(id).add(d.archetype);
    }
    return new Map([...types].map(([id, names]) => [id, names.size]));
  }
  /** A deck can contain the same card in two sections; the total counts it once. */
  function cardSectionUsage(id, decks) {
    const counts = { all: 0, main: 0, extra: 0, side: 0 };
    for (const d of decks) {
      let found = false;
      for (const section of ['main', 'extra', 'side']) if (d[section].has(id)) {
        counts[section]++;
        found = true;
      }
      if (found) counts.all++;
    }
    return counts;
  }
  /** Recorded copies in the chosen section or across all three, using canonical IDs. */
  function recordedCardCopies(id, deck, section = 'all') {
    return (section === 'all' ? ['main', 'extra', 'side'] : [section]).reduce((n, key) => n + (deck[key]?.get(id) || 0), 0);
  }
  /** Distribution of recorded copies among the matching lists, by section or across all three. */
  function cardCopyCounts(id, decks, section = 'all') {
    const counts = new Map();
    for (const d of decks) {
      const copies = recordedCardCopies(id, d, section);
      if (Number.isSafeInteger(copies) && copies > 0) counts.set(copies, (counts.get(copies) || 0) + 1);
    }
    return [...counts].sort((a, b) => a[0] - b[0]);
  }
  /**
   * Cards that turn up beside one card more often than in the format as a whole, so staples
   * found in nearly every deck don't crowd out its real partners. `decks` is one format.
   */
  function playedWith(id, decks, limit = 8, section = 'all') {
    const cardsOf = d => new Set([d.main, d.extra, d.side].flatMap(m => [...m.keys()]));
    const all = new Map(), beside = new Map(); let using = 0;
    for (const d of decks) {
      const cards = cardsOf(d), here = section === 'all' ? cards.has(id) : d[section].has(id); using += here;
      for (const c of cards) { all.set(c, (all.get(c) || 0) + 1); if (here && c !== id) beside.set(c, (beside.get(c) || 0) + 1); }
    }
    if (using < 5) return { using, cards: [] };
    const cards = [...beside].map(([c, n]) => ({ id: c, decks: n, share: n / using, extra: n / using - all.get(c) / decks.length }))
      .filter(c => c.share >= .25 && c.extra >= .1).sort((a, b) => b.extra - a.extra || b.decks - a.decks || a.id - b.id)
      .slice(0, limit).sort((a, b) => b.share - a.share || b.extra - a.extra || a.id - b.id);
    return { using, cards };
  }
  /** Copies of each card kind, as [kind, copies]. Cards missing from the catalog are left out. */
  /** A deck as a paper list: [label, copies, [[name, n], …]], cards by name. A card the catalog doesn't know goes under Other. */
  function paperList({ main, extra, side }, cards) {
    const groups = new Map(['Monsters', 'Spells', 'Traps', 'Other', 'Extra Deck', 'Side Deck'].map(k => [k, []]));
    const put = (k, id, n) => groups.get(k).push([cards.get(id)?.name ?? `Card #${id}`, n]);
    for (const [id, n] of main) { const kind = cards.get(id)?.type.match(/Monster|Spell|Trap/)?.[0]; put(kind ? kind + 's' : 'Other', id, n); }
    for (const [id, n] of extra) put('Extra Deck', id, n);
    for (const [id, n] of side) put('Side Deck', id, n);
    return [...groups].filter(([, rows]) => rows.length).map(([k, rows]) => [k, rows.reduce((sum, [, n]) => sum + n, 0), rows.sort((a, b) => a[0].localeCompare(b[0], 'en'))]);
  }
  function typeMix(section, cards) {
    const n = { monster: 0, spell: 0, trap: 0 };
    for (const [id, copies] of section) { const t = cards.get(id)?.type; if (t) n[/Spell/.test(t) ? 'spell' : /Trap/.test(t) ? 'trap' : 'monster'] += copies; }
    return Object.entries(n).filter(kind => kind[1]);
  }
  const EVENT_KINDS = [['ycs', 'YCS'], ['championship', 'Championships'], ['regional', 'Regionals'], ['other', 'Other']];
  /** What kind of tournament a recorded name describes. YCSJ is Japan's YCS. Side events at a national count as other. */
  const eventKind = name => /\bYCSJ?\b/.test(name) ? 'ycs' : /\bRegional\b/i.test(name) ? 'regional' : /\bWCQ|\bchampionships?\b/i.test(name) ? 'championship' : 'other';
  /** Where a recorded deck finished: 1 for a winner, the largest place it could be for "Top 8", 9999 when unknown. */
  const placing = p => /^(winner|champion|1st place)$/i.test(p) ? 1 : /^(runner-up|finalist)$/i.test(p) ? 2 : +(String(p).match(/\d+/)?.[0] ?? 9999);
  /** The finish as recorded, or Infinity for a label that isn't one. Top N is a cutoff, not an exact place. */
  const recordedPlace = p => /^(winner|champion|runner-up|finalist|top [1-9]\d*|standing [1-9]\d*|[1-9]\d*(st|nd|rd|th) place)$/i.test(p || '') ? placing(p) : Infinity;
  /** Sort only the supplied recorded lists. A Top N is a cutoff, not an exact placing. */
  function sortCardLists(decks, eventOf, mode = 'recent') {
    const newest = (a, b) => eventOf(b).date.localeCompare(eventOf(a).date);
    return decks.slice().sort((a, b) => mode === 'finish'
      ? recordedPlace(a.placement) - recordedPlace(b.placement) || newest(a, b) || a.id - b.id
      : newest(a, b) || placing(a.placement) - placing(b.placement) || a.id - b.id);
  }
  const FINISHES = [[1, 'Winner'], [2, 'Runner-Up'], ...[4, 8, 16, 32, 64, 128].map(n => [n, `Top ${n}`]), [Infinity, 'Other']];
  /** The best finish group a recorded deck belongs to. Each deck is in only one. */
  const finishOf = p => FINISHES.find(([n]) => recordedPlace(p) <= n)[1];
  /** How many decks are in each finish group, best first, leaving out the empty ones. */
  function finishCounts(ds) {
    const n = new Map(); for (const d of ds) { const f = finishOf(d.placement); n.set(f, (n.get(f) || 0) + 1); }
    return FINISHES.flatMap(([, f]) => n.has(f) ? [[f, n.get(f)]] : []);
  }
  /**
   * Deck types first recorded in their format on or after `since`, as "format/name". The same words in another
   * order are the same deck, and a format with nothing recorded before then has no new decks.
   */
  function newTypes(decks, eventOf, since) {
    const words = name => normalize(name).split(' ').sort().join(' '), first = new Map(), start = new Map();
    const earliest = (map, key, date) => { if (!map.has(key) || date < map.get(key)) map.set(key, date); };
    for (const d of decks) { const { format, date } = eventOf(d); earliest(start, format, date); earliest(first, `${format}/${words(d.archetype)}`, date); }
    return new Set(decks.filter(d => { const f = eventOf(d).format; return start.get(f) < since && first.get(`${f}/${words(d.archetype)}`) >= since; }).map(d => `${eventOf(d).format}/${d.archetype}`));
  }
  /** Cards first recorded in a format on or after `since`, with how many of its decks play each. Null with nothing older to compare. */
  function newCards(decks, eventOf, since, format, section = 'all') {
    const known = new Set(), found = new Map(); let older = false;
    for (const d of decks) {
      const event = eventOf(d); if (event.format !== format || !event.date) continue;
      if (event.date < since) { older = true; for (const id of cardsIn(d).keys()) known.add(id); }
      else for (const id of cardsIn(d, section).keys()) found.set(id, (found.get(id) || 0) + 1);
    }
    return older ? new Map([...found].filter(([id]) => !known.has(id))) : null;
  }
  const wins = ds => ds.filter(d => placing(d.placement) === 1).length;
  /** What a recorded list costs, Side Deck included. Null when a card has no price or the Main Deck is incomplete. */
  function deckPrice(d, cards) {
    if (size(d.main) < 40) return null;
    let total = 0;
    for (const part of [d.main, d.extra, d.side]) for (const [id, n] of part) { const p = cards.get(id)?.price; if (!p) return null; total += p * n; }
    return total;
  }
  /** The cards that cost a list the most, all copies in every section together, and their share of its price. */
  function priciestCards(d, cards, limit = 5) {
    const copies = new Map(); let total = 0;
    for (const part of [d.main, d.extra, d.side]) for (const [id, n] of part) copies.set(id, (copies.get(id) || 0) + n);
    const rows = [...copies].map(([id, n]) => ({ id, copies: n, cost: (cards.get(id)?.price || 0) * n })).filter(r => r.cost > 0);
    for (const r of rows) total += r.cost;
    return rows.sort((a, b) => b.cost - a.cost || a.id - b.id).slice(0, limit).map(r => ({ ...r, share: r.cost / total }));
  }
  /** What a typical list costs to put together: its priciest cards, then all the others as one sum. */
  function typicalCost(sections, cards, limit = 8) {
    const d = { main: sections.main || new Map(), extra: sections.extra || new Map(), side: sections.side || new Map() }, parts = [d.main, d.extra, d.side];
    const total = parts.reduce((sum, part) => sum + [...part].reduce((n, [id, copies]) => n + (cards.get(id)?.price || 0) * copies, 0), 0);
    const copies = parts.reduce((sum, part) => sum + size(part), 0), top = priciestCards(d, cards, limit);
    const unpriced = parts.reduce((sum, part) => sum + [...part].reduce((n, [id, k]) => n + (cards.get(id)?.price ? 0 : k), 0), 0);
    return { total, top, unpriced, rest: { copies: copies - unpriced - top.reduce((n, r) => n + r.copies, 0), cost: Math.max(0, total - top.reduce((n, r) => n + r.cost, 0)) } };
  }
  /** Verified full lists in the same format that swap the fewest cards. Newest first when tied. */
  function closestLists(target, decks, eventOf, verified, limit = 5) {
    const { format } = eventOf(target), full = d => completeRecordedDeck(d, verified), sum = (diff, side) => diff.reduce((n, part) => n + size(part[side]), 0);
    if (!full(target)) return [];
    return decks.filter(d => d.id !== target.id && full(d) && eventOf(d).format === format)
      .map(deck => { const diff = sectionDiff(target, deck); return { deck, diff, changed: Math.max(sum(diff, 'mine'), sum(diff, 'theirs')) }; })
      .sort((a, b) => a.changed - b.changed || eventOf(b.deck).date.localeCompare(eventOf(a.deck).date) || b.deck.id - a.deck.id).slice(0, limit);
  }
  /* ---- which cards add which from the Deck, read from their text ---- */
  const QUOTED = String.raw`"[^"]+"`, RACES = 'Beast-Warrior|Winged Beast|Sea Serpent|Divine-Beast|Spellcaster|Illusion|Dinosaur|Warrior|Machine|Dragon|Fairy|Fiend|Beast|Cyberse|Aqua|Insect|Zombie|Rock|Plant|Psychic|Reptile|Pyro|Thunder|Fish|Wyrm';
  const oneOf = part => `(?:${part})(?:(?:, or |, | or )(?:${part}))*(?![\\w-])`, namesIn = text => [...text.matchAll(/"([^"]+)"/g)].map(m => m[1]);
  const token = (pattern, read) => [new RegExp(`^${pattern}\\s*`), read];
  const ADD_TOKENS = [
    token(`non-(${RACES}|DARK|LIGHT|EARTH|WATER|FIRE|WIND)(?![\\w-])`, (w, m) => { w.not = m[1]; }),
    token(`(${oneOf('DARK|LIGHT|EARTH|WATER|FIRE|WIND|DIVINE')})`, (w, m) => { w.attributes = m[1].split(/, or |, | or /); }),
    token(`(${oneOf(RACES)})`, (w, m) => { w.races = m[1].split(/, or |, | or /); }),
    token('Level (\\d+) or (lower|higher)', (w, m) => { w.level = m[2] === 'lower' ? [0, +m[1]] : [+m[1], 99]; }),
    token('Level (\\d+)(?! or \\d)(?!,)', (w, m) => { w.level = [+m[1], +m[1]]; }),
    token(`(${oneOf(QUOTED)})`, (w, m) => { w.names = namesIn(m[1]); }),
    token('(Ritual|Pendulum|Tuner|Gemini|Spirit|Union|Toon|Flip) [Mm]onsters?(?: Cards?)?', (w, m) => { w.kind = 'monster'; w.type = m[1]; }),
    token('Tuners?(?= |$)', w => { w.kind = 'monster'; w.type = 'Tuner'; }),
    token('Normal Monsters?', w => { w.kind = 'monster'; w.type = 'Normal'; }),
    token('(Ritual|Field|Equip|Quick-Play|Continuous|Normal|Counter)(?: or (Ritual|Field|Equip|Quick-Play|Continuous|Normal|Counter))? (Spell|Trap)s?(?:/(?:Spell|Trap)s?)?(?: Cards?)?(?!\\w)', (w, m) => { w.kind = /\//.test(m[0]) ? 'spell/trap' : m[3].toLowerCase(); w.icons = [m[1], m[2]].filter(Boolean); }),
    token('(?:Spells?/Traps?|Spell or Trap|Spell/Trap)(?: Cards?)?(?!\\w)', w => { w.kind = 'spell/trap'; }),
    token('(Spell|Trap|[Mm]onster|[Cc]ard)s?(?: Cards?)?(?!\\w)', (w, m) => { w.kind = m[1].toLowerCase(); })
  ];
  const ADD_ENDINGS = [
    token(`that (?:specifically )?(?:mentions?|lists?) (?:the card )?(${oneOf(QUOTED)}|it(?!\\w))(?: in (?:its|their) texts?)?`, (w, m) => { w.mentions = m[1] === 'it' ? 'it' : namesIn(m[1]); }),
    token('with (\\d+)(?: or (less|more))? (ATK|DEF)(?! and)', (w, m) => { w[m[3].toLowerCase()] = m[2] === 'less' ? [0, +m[1]] : m[2] ? [+m[1], 1e6] : [+m[1], +m[1]]; }),
    token('with (?:a )?different (?:card )?(?:names?|Attributes?|Types?|Levels?)(?: from each other)?', () => {}),
    token(`,? ?\\(?except (${oneOf(QUOTED)}|this card)\\)?,?`, (w, m) => { w.except = m[1] === 'this card' ? ['this card'] : namesIn(m[1]); })
  ];
  /** One way of naming cards, such as `Level 4 or lower "Toon" monster`. Null unless every word is understood. */
  function readWanted(text) {
    const wanted = {}; let rest = text.trim();
    const eat = list => { for (const [re, read] of list) { const m = rest.match(re); if (m) { read(wanted, m); rest = rest.slice(m[0].length); return true; } } return false; };
    while (rest && !wanted.kind && eat(ADD_TOKENS)) { /* description, then what it is */ }
    while (rest && eat(ADD_ENDINGS)) { /* conditions after it */ }
    if (rest.replace(/^,$/, '')) return null;
    if (!wanted.kind && (!wanted.names || Object.keys(wanted).some(k => k !== 'names' && k !== 'except'))) return null;
    // "1 monster" or "1 Spell/Trap" alone nearly always leans on words elsewhere in the text.
    return Object.keys(wanted).some(k => k !== 'kind' && k !== 'except') ? wanted : null;
  }
  const ADDS = [
    /\badd (?:up to )?(?:\d+|any number of) ([^.;●\n]+?) from your (?:Deck|(?:Deck|GY|banishment)(?:(?:,|,? (?:or|and\/or)) (?:Deck|GY|banishment))+),? to (?:your|the) hand([^.;●\n]{0,200})/gi,
    /\btake (?:up to )?(?:\d+|any number of) ([^.;●\n]+?) from your Deck,? and (?:either )?add (?:it|them) to your hand([^.;●\n]{0,120})/gi
  ];
  const ADD_MENTIONS = new RegExp(`^,? (that (?:specifically )?(?:mentions?|lists?) (?:the card )?${oneOf(QUOTED)}(?: in (?:its|their) texts?)?)`), ADD_EXCEPT = new RegExp(`^,? \\(?except (?:(${oneOf(QUOTED)}|this card)|an? ([^,.;]+?)(?=,|$))`);
  /** Every kind of card this text says it can add from the Deck to the hand. Wording it can't fully follow is left out. */
  function cardAdds(text) {
    const found = [];
    for (const re of ADDS) for (const [match, first, last] of String(text ?? '').replace(/-Type\b/g, '').matchAll(re)) {
      if (!/\bDeck\b/.test(match)) continue; // "from your GY or banishment"
      // A condition can follow the hand: "to your hand that mentions …".
      const names = last.match(ADD_MENTIONS), wants = names ? `${first} ${names[1]}` : first, tail = names ? last.slice(names[0].length) : last;
      // Limits set by another card, such as "ATK less than that monster", leave every match possible.
      if (/^,? \(?(?:with|that|whose|which|of|from|but not)\b/.test(tail) && !/^,? (?:with a different name\b|that has ATK less than or equal to that\b)/.test(tail)) continue;
      const except = tail.match(ADD_EXCEPT), unlike = except?.[2] ? readWanted(except[2]) : null;
      if (!except && /^,? \(?except\b/.test(tail) || except?.[2] && !unlike) continue;
      let named = [];
      for (const part of wants.split(/,? (?:and\/or|or|and) (?=\d+ )|(?<=(?:Spell|Trap|monster|card)s?),? or (?=")/)) {
        const wanted = readWanted(part.replace(/^\d+ /, ''));
        if (!wanted) { named = namesIn(part); continue; }
        if (wanted.mentions === 'it') { if (named.length !== 1) continue; wanted.mentions = named; }
        if (wanted.names) named = wanted.names;
        if (unlike) wanted.unlike = unlike;
        else if (except) wanted.except = [...(wanted.except || []), ...(except[1] === 'this card' ? ['this card'] : namesIn(except[1]))];
        found.push(wanted);
      }
    }
    return found;
  }
  /** Match the printed series anywhere in the name: "Geargia" in "Geargiarmor",
   * "lswarm" in "Evilswarm", and "Toon" in "Toon World" but not lowercase "Cartoon".
   * Explicit treated-as and not-treated-as text is checked separately. */
  const inSeries = (name, series) => name.includes(series);
  function cardFinder(cards, texts) {
    const byId = new Map(cards.map(c => [c.id, c])), adds = new Map();
    const treated = (text, not) => [...text.matchAll(not ? /\bnot treated as (?:an? )?("[^"]+")/g : /\b(?:always|also)(?: always)? treated as (?:an? )?("[^"]+"(?:(?:,? and |,? or |, )"[^"]+")*)/g)].flatMap(m => namesIn(m[1]));
    for (const c of cards) { const text = texts[c.id]; if (text && /\b(?:add|take)\b/i.test(text)) { const wants = cardAdds(text); if (wants.length) adds.set(c.id, wants); } }
    const between = (value, range) => !range || Number.isFinite(value) && value >= range[0] && value <= range[1];
    /** How closely a card is asked for: 3 by name, 2 by series, 1 by its stats, 0 not at all. */
    function fits(target, wanted, finder) {
      const { type, race } = target, text = texts[target.id] || '', spell = type === 'Spell Card', trap = type === 'Trap Card';
      if (EXTRA_TYPE.test(type) || /Token|Skill/.test(type)) return 0; // never in the Main Deck
      if ((wanted.except || []).some(name => name === 'this card' ? target.id === finder.id : name === target.name)) return 0;
      if (wanted.unlike && fits(target, wanted.unlike, finder)) return 0;
      const { kind } = wanted, monster = !spell && !trap;
      if (kind === 'monster' && !monster || kind === 'spell' && !spell || kind === 'trap' && !trap || kind === 'spell/trap' && monster) return 0;
      if (wanted.icons && !wanted.icons.includes(race) || wanted.type && !type.includes(wanted.type)) return 0;
      if ((wanted.races || wanted.attributes || wanted.level || wanted.not || wanted.atk || wanted.def) && !monster) return 0;
      if (wanted.races && !wanted.races.includes(race) || wanted.attributes && !wanted.attributes.includes(target.attribute) || wanted.not && [race, target.attribute].includes(wanted.not)) return 0;
      if (!between(target.level, wanted.level) || !between(target.atk, wanted.atk) || !between(target.def, wanted.def)) return 0;
      if (wanted.mentions && (wanted.mentions.includes(target.name) || !wanted.mentions.some(name => text.includes(`"${name}"`)))) return 0;
      if (!wanted.names) return wanted.mentions ? 3 : 1;
      if (!kind) return wanted.names.includes(target.name) ? 3 : 0;
      const as = treated(text), not = treated(text, true);
      return wanted.names.some(name => !not.includes(name) && (inSeries(target.name, name) || as.includes(name))) ? 2 : 0;
    }
    const best = (target, finder) => Math.max(0, ...(adds.get(finder.id) || []).map(wanted => fits(target, wanted, finder)));
    const rows = (list, score) => list.map(c => ({ id: c.id, how: score(c) })).filter(r => r.how);
    return {
      /** Cards that can add this one, closest first. */
      addedBy: id => { const target = byId.get(id); return target ? rows([...adds.keys()].map(k => byId.get(k)), finder => best(target, finder)).sort((a, b) => b.how - a.how || a.id - b.id) : []; },
      /** Cards this one can add. */
      canAdd: id => { const finder = byId.get(id); return finder && adds.has(id) ? rows(cards, target => best(target, finder)).sort((a, b) => b.how - a.how || a.id - b.id) : []; }
    };
  }
  /** Which of `ids` add which others, as [{ id, adds }] in the given order. Copies of itself don't count. */
  function deckSearches(finder, ids) {
    const inDeck = new Set(ids);
    return [...inDeck].map(id => ({ id, adds: finder.canAdd(id).map(r => r.id).filter(x => x !== id && inDeck.has(x)) })).filter(r => r.adds.length);
  }
  return { CARD_KINDS, cardAdds, cardFinder, deckSearches, newTypes, newCards, recordedPlace, sortCardLists, finishOf, finishCounts, closestLists, completeRecordedDeck, priciestCards, typicalCost, closestNames, cardSearchLink, readCardSearch, eventResultLink, readEventResultLink, banlistResearchLink, readBanlistResearchLink, researchListLink, readResearchListLink, marketResearchLink, readMarketResearchLink, cardUsageLink, readCardUsageLink, typeResearchLink, readTypeResearchLink, keyCards, cardSets, similarDecks, compareTypes, fullTypeLists, compareTypeLink, readCompareTypeLink, topByMonth, topByFormat, cardTrends, restrictionDifferences, listDrops, listMoves, listSampleCounts, cardChanges, rarePicks, cardNameMatcher, deckSearchMatcher, placing, EVENT_KINDS, eventKind, wins, deckPrice, typeMix, paperList, readFollows, toggleFollow, newestId, isExtra: type => EXTRA_TYPE.test(type), cardTextIndex, cardTextMatcher, monsterScale, hasMonsterStat, monsterStat, compareMonsterStats, matchesMonsterFilters, matchesCardLimit, isOcgOnly, matchesGenesysPoints, cardSectionUsage, mostPlayed, recordedPeriod, recordedDebutPeriod, recentMostPlayed, recordedCardCopies, cardCopyCounts, deckTypesPlaying, playedWith, openingChance, shuffled, parseDeck, formatParsedDeck, deckProblems, closestDecks, deckDiff, sectionDiff, normalize, size, sectionStats, sampleDeck, cardShares, formatYdk, ydkFilename, compareDecks, deckTrends, useByMonth, listTypeRank };
});
