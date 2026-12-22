/* Browser port of Deck Lab's deterministic engine: ruling_entities.py and deck_lab.py.
   source/parity.py checks it against the original Python. No card names are hardcoded. */
(function (root, make) {
  if (typeof module === 'object' && module.exports) module.exports = make();
  else root.DeckLab = make();
})(this, function () {
  'use strict';
  const ORDINARY = new Set((
    'a an the i me my mine you your yours he she it its we they them their this ' +
    'that these those and or but if then so as at by in on to of for from with ' +
    'without into after before during until while when where what which who why ' +
    'how can could should would will may must do does did is are was were be ' +
    'been being have has had no not yes all any another each either both other ' +
    'same some one two three first last only also still there here about against ' +
    'take takes taking took give gives given get gets go goes over under out ' +
    'happen happens happening leave leaves left lose loses lost win wins won ' +
    'reduce reduced reduction zero prevent prevents prevention stop stops allow ' +
    'allowed legal illegal work works happen need needs mean means apply applies ' +
    'response responses respond responding interaction interactions situation ' +
    'example possible trigger triggers triggered triggering timing restriction ' +
    'restrictions condition conditions cause causes causing reason result results ' +
    'success successful correctly incorrect correct missing additional again ' +
    'because whether instead now once more less reasoning question answer change ' +
    'recall exchange return remove search draw attack defense damage destroy ' +
    'destruction negate negated target targeting protect protection effect effects ' +
    'card cards monster monsters spell spells trap traps player players opponent ' +
    'opponents control controls controlled activate activates activated activation ' +
    'use using chain chains resolve resolves resolution summon summons summoned ' +
    'special normal tribute ritual fusion synchro xyz link pendulum tuner reptile ' +
    'dragon warrior fiend fairy beast machine aqua pyro thunder insect plant fish ' +
    'zombie rock psychic cyberse dinosaur wind water fire earth light dark quick ' +
    'field hand deck graveyard gy banished face up down set turn phase cost costs ' +
    'pay paid send sent discard equip equipped counter counters token tokens ' +
    'battle end standby main continuous current previous faceup facedown').split(' '));
  const CUES = new Set((
    'activate activates activated activation use using summon summoned control ' +
    'controls controlled set chain target targeting search discard tribute reveal ' +
    'send sent draw named called').split(' '));
  const fold = s => s.normalize('NFKD').toLowerCase().replace(/ß/g, 'ss').replace(/\p{M}/gu, '');
  const normalizeName = v => fold(String(v ?? '')).replace(/[^a-z0-9]+/g, ' ').trim();
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;

  function tokenize(question) {
    let text = ''; const at = [];
    for (let i = 0; i < question.length; i++) for (const c of fold(question[i])) {
      text += /[a-z0-9]/.test(c) ? c : ' '; at.push(i);
    }
    return [...text.matchAll(/[a-z0-9]+/g)].map(m => ({
      value: m[0], start: at[m.index], end: at[m.index + m[0].length - 1] + 1 }));
  }

  // difflib.SequenceMatcher(None, a, b).ratio() for short words
  function ratio(a, b) {
    const matched = (al, ah, bl, bh) => {
      let bi = al, bj = bl, best = 0;
      for (let i = al; i < ah; i++) for (let j = bl; j < bh; j++) {
        let k = 0; while (i + k < ah && j + k < bh && a[i + k] === b[j + k]) k++;
        if (k > best) { best = k; bi = i; bj = j; }
      }
      return best ? best + matched(al, bi, bl, bj) + matched(bi + best, ah, bj + best, bh) : 0;
    };
    return 2 * matched(0, a.length, 0, b.length) / (a.length + b.length);
  }

  function indexCatalog(rows) {
    const trie = new Map(), fragments = new Map(), words = new Map(), prefixes = new Map(), acronyms = new Map(), names = [];
    let maxWords = 0;
    const put = (m, k, c) => { const s = m.get(k); if (s) s.add(c); else m.set(k, new Set([c])); };
    for (const card of rows) {
      const norm = normalizeName(card.name); if (!norm) continue;
      const parts = norm.split(' '); maxWords = Math.max(maxWords, parts.length); names.push([parts, card]);
      let node = trie;
      for (const p of parts) { if (!node.has(p)) node.set(p, new Map()); node = node.get(p); }
      put(node, null, card);
      for (let s = 0; s < parts.length; s++) for (let e = s + 2; e <= parts.length; e++) {
        const f = parts.slice(s, e), key = f.join(' ');
        if (key.length >= 7 && f.some(p => p.length >= 3 && !ORDINARY.has(p))) put(fragments, key, card);
      }
      for (const p of new Set(parts)) {
        if (p.length < 3 || ORDINARY.has(p)) continue;
        put(words, p, card);
        for (let n = 4; n < p.length; n++) put(prefixes, p.slice(0, n), card);
      }
      if (parts.length >= 2 && parts.length <= 8) put(acronyms, parts.map(p => p[0]).join(''), card);
    }
    return { trie, fragments, words, prefixes, acronyms, names, maxWords };
  }

  const sorted = set => [...new Set(set)].sort((a, b) => cmp(a.name, b.name) || cmp(String(a.id), String(b.id)));
  const overlap = (a, b, c, d) => a < d && c < b;

  function commonTitle(q, t, s, e) {
    const a = t[s].start, b = t[e - 1].end, before = q.slice(0, a).trimEnd(), after = q.slice(b).trimStart();
    if (before && after && `"'“‘`.includes(before.at(-1)) && `"'”’`.includes(after[0])) return true;
    return /\p{Lu}/u.test(q.slice(a, b)) && t.slice(Math.max(0, s - 3), s).some(x => CUES.has(x.value));
  }

  /** Resolved and ambiguous card mentions, with spans into the original question. */
  function findMentions(question, index) {
    const q = String(question || ''), t = tokenize(q); if (!t.length) return [];
    const exact = [];
    for (let s = 0; s < t.length; s++) {
      let node = index.trie;
      for (let e = s; e < Math.min(t.length, s + index.maxWords); e++) {
        node = node.get(t[e].value); if (!node) break;
        if (node.has(null) && (t.slice(s, e + 1).some(x => !ORDINARY.has(x.value)) || commonTitle(q, t, s, e + 1)))
          exact.push({ s, e: e + 1, c: node.get(null) });
      }
    }
    let hits = [];
    const outer = exact.filter(x => !exact.some(o => o !== x && o.s <= x.s && o.e >= x.e));
    for (const x of outer.sort((a, b) => a.s - b.s || a.e - b.e)) {
      const over = hits.filter(h => overlap(x.s, x.e, h.s, h.e));
      if (over.length) {
        hits = hits.filter(h => !over.includes(h));
        hits.push({ s: Math.min(x.s, ...over.map(h => h.s)), e: Math.max(x.e, ...over.map(h => h.e)),
          c: sorted([...x.c, ...over.flatMap(h => h.c)]), score: 1, origin: 'overlapping full names' });
      } else hits.push({ s: x.s, e: x.e, c: sorted(x.c), score: 1, origin: 'full name' });
    }
    const near = new Map();
    for (const [parts, card] of index.names) {
      if (parts.length < 3) continue;
      for (let s = 0; s + parts.length <= t.length; s++) {
        const e = s + parts.length; let diff = -1, n = 0;
        for (let i = 0; i < parts.length && n < 2; i++) if (parts[i] !== t[s + i].value) { diff = i; n++; }
        if (n !== 1 || hits.some(h => overlap(s, e, h.s, h.e))) continue;
        const a = parts[diff], b = t[s + diff].value;
        if (Math.min(a.length, b.length) < 4 || ratio(a, b) < .8) continue;
        const k = s + ',' + e; if (!near.has(k)) near.set(k, { s, e, c: [] }); near.get(k).c.push(card);
      }
    }
    for (const x of [...near.values()].sort((a, b) => (b.e - b.s) - (a.e - a.s) || a.s - b.s))
      if (!hits.some(h => overlap(x.s, x.e, h.s, h.e))) hits.push({ ...x, c: sorted(x.c), score: .95, origin: 'near full name' });

    const occupied = hits.map(h => [h.s, h.e]), fallback = [];
    for (let s = 0; s < t.length; s++) {
      if (occupied.some(o => o[0] <= s && s < o[1])) continue;
      for (let e = s + 2; e <= Math.min(t.length, s + index.maxWords); e++) {
        if (occupied.some(o => overlap(s, e, o[0], o[1]))) break;
        const c = index.fragments.get(t.slice(s, e).map(x => x.value).join(' '));
        if (c) fallback.push({ s, e, c: sorted(c), score: .92, origin: 'name fragment' });
      }
      const v = t[s].value, raw = q.slice(t[s].start, t[s].end); if (ORDINARY.has(v)) continue;
      const literal = index.words.get(v);
      if (v.length >= 2 && v.length <= 8 && raw === raw.toUpperCase() && raw !== raw.toLowerCase() && index.acronyms.has(v))
        fallback.push({ s, e: s + 1, c: sorted([...index.acronyms.get(v), ...(literal || [])]), score: .9, origin: literal ? 'acronym or word match' : 'acronym' });
      else if (literal) fallback.push({ s, e: s + 1, c: sorted(literal), score: .9, origin: 'word match' });
      else if (index.prefixes.has(v)) fallback.push({ s, e: s + 1, c: sorted(index.prefixes.get(v)), score: .8, origin: 'word stem' });
    }
    fallback.sort((a, b) => (b.e - b.s) - (a.e - a.s) || b.score - a.score || a.s - b.s);
    for (const h of fallback) if (!occupied.some(o => overlap(h.s, h.e, o[0], o[1]))) { hits.push(h); occupied.push([h.s, h.e]); }
    return hits.sort((a, b) => a.s - b.s).map(h => ({ start: t[h.s].start, end: t[h.e - 1].end,
      text: q.slice(t[h.s].start, t[h.e - 1].end), candidates: h.c, score: h.score, origin: h.origin }));
  }

  /* ---- Decks. A deck is {main, extra, side}, each a Map of card id -> copies. ---- */
  const size = part => [...part.values()].reduce((a, b) => a + b, 0);

  function parseDeck(text, byId, byName) {
    if (text.length > 50000) throw Error('That list is too long.');
    const deck = { main: new Map(), extra: new Map(), side: new Map() }, errors = []; let section = 'main';
    text.replace(/^\ufeff/, '').split(/\r?\n/).forEach((raw, i) => {
      const line = raw.trim(); if (!line) return;
      const header = line.toLowerCase().replace(/^[#! :]+|[#! :]+$/g, '');
      if (/^(main|extra|side)( deck)?$/.test(header)) { section = header.split(' ')[0]; return; }
      if (/^(#|\/\/)/.test(line)) return;
      let qty = 1, id = line; const m = line.match(/^(\d+)\s*[xX]?\s+(.+)$/);
      if (m && !byName.has(normalizeName(line))) { qty = +m[1]; id = m[2]; }
      let card;
      if (/^\d+$/.test(id)) card = byId.get(+id);
      else { const c = byName.get(normalizeName(id)) || []; card = c.length === 1 ? c[0] : null; }
      if (!card || qty < 1 || qty > 3) { errors.push(`Line ${i + 1}: unknown card or invalid copy count: ${line.slice(0, 80)}`); return; }
      if (card.type === 'Token') return;
      deck[section].set(card.id, (deck[section].get(card.id) || 0) + qty);
    });
    if (errors.length) throw Error(errors.slice(0, 12).join('\n'));
    if (!deck.main.size) throw Error('Include a Main Deck, using #main or Main Deck as the header.');
    const totals = new Map();
    for (const s of ['main', 'extra', 'side']) for (const [id, n] of deck[s]) totals.set(id, (totals.get(id) || 0) + n);
    if (Math.max(...totals.values()) > 3) throw Error('A card has more than three copies across Main, Extra and Side.');
    if (size(totals) > 90) throw Error('The list has more than 90 cards.');
    return deck;
  }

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

  /** Shared cards weighted by inverse corpus frequency, so staples count for less. */
  function matchArchetypes(deck, decks) {
    const ids = d => new Set([...d.main.keys(), ...d.extra.keys()]), source = ids(deck), sets = decks.map(ids), freq = new Map();
    for (const s of sets) for (const id of s) freq.set(id, (freq.get(id) || 0) + 1);
    const N = decks.length + 1, w = id => Math.log(N / ((freq.get(id) || 0) + 1)) + .1, sum = s => { let t = 0; for (const id of s) t += w(id); return t; };
    const mine = sum(source), groups = new Map();
    decks.forEach((d, i) => {
      if (!d.archetype || d.archetype === 'Unknown' || !sets[i].size) return;
      const score = 2 * sum([...source].filter(id => sets[i].has(id))) / (mine + sum(sets[i]));
      if (!groups.has(d.archetype)) groups.set(d.archetype, []); groups.get(d.archetype).push(score);
    });
    return [...groups].filter(([, s]) => Math.max(...s) > 0).map(([archetype, s]) => {
      const top = s.sort((a, b) => b - a).slice(0, 3);
      return { archetype, lists: s.length, score: top.reduce((a, b) => a + b, 0) / top.length };
    }).sort((a, b) => b.score - a.score || b.lists - a.lists || cmp(a.archetype, b.archetype));
  }

  /** Chance of opening at least one of `copies` cards. */
  function openingProbability(deckSize, copies, hand = 5) {
    if (copies < 0 || copies > deckSize || hand < 0 || hand > deckSize) throw Error('Invalid counts.');
    let miss = 1; for (let i = 0; i < hand; i++) miss *= Math.max(0, deckSize - copies - i) / (deckSize - i);
    return 1 - miss;
  }

  return { normalizeName, tokenize, ratio, indexCatalog, findMentions, parseDeck, sectionStats, sampleDeck, matchArchetypes, openingProbability, size, ORDINARY };
});
