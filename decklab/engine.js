/* Browser port of Deck Lab's sample-deck builder (deck_lab.py).
   source/parity.py checks it against the original Python. */
(function (root, make) {
  if (typeof module === 'object' && module.exports) module.exports = make();
  else root.DeckLab = make();
})(this, function () {
  'use strict';
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  const normalize = v => String(v ?? '').normalize('NFKD').toLowerCase().replace(/\p{M}/gu, '').replace(/[^a-z0-9]+/g, ' ').trim();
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
  return { normalize, size, sectionStats, sampleDeck };
});
