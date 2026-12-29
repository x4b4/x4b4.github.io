// Comparing two deck types: key cards in both, or key in only one, with each one's share.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const run = (from, n) => Array.from({ length: n }, (_, i) => from + i);
const deck = (main, extra = [], copies = 3) => ({ main: new Map(main.map(id => [id, copies])), extra: new Map(extra.map(id => [id, 1])), side: new Map([[999, 3]]) });
const a = [...Array(3).fill(deck(run(1, 14), [50])), ...Array(2).fill(deck([...run(1, 13), 77]))];
const b = [...Array(4).fill(deck([...run(1, 12), 60, 61], [50])), deck([...run(1, 12), 14, 60])];
const got = L.compareTypes(a, b, id => String(id).padStart(4, '0'));
assert.deepEqual(got.both.map(r => r.id), [...run(1, 12), 50]);           // most played first, then by name
assert.deepEqual(got.both.at(-1), { id: 50, a: .6, b: .8 });              // Extra Deck counts
assert.deepEqual(got.onlyA, [{ id: 13, a: 1, b: 0 }, { id: 14, a: .6, b: .2 }]); // key in one, still played in the other
assert.deepEqual(got.onlyB, [{ id: 60, a: 0, b: 1 }, { id: 61, a: 0, b: .8 }]);
assert.ok(![...got.both, ...got.onlyA, ...got.onlyB].some(r => r.id === 999 || r.id === 77)); // no side cards, no one-offs
assert.equal(L.compareTypes(a, b.slice(1)), null);                         // too few lists
assert.equal(L.compareTypes([...a.slice(1), deck([1])], b), null);         // an incomplete list doesn't count
// The sample count excludes partial/oversized Main Decks and keeps the exact limits.
assert.deepEqual(L.fullTypeLists([deck(run(1, 13)), deck(run(1, 14)), deck(run(1, 20)), deck(run(1, 21))]).map(d => L.size(d.main)), [42, 60]);
const exact = n => ({ main: new Map([[1, n]]) });
assert.deepEqual(L.fullTypeLists([exact(39), exact(40), exact(60), exact(61)]).map(d => L.size(d.main)), [40, 60]);
// Both names survive special characters; old links and unknown periods keep all recorded.
const names = ['A/B ? | C', 'D & E %'];
for (const period of ['all', '30', '90', 'list']) {
  const link = L.compareTypeLink('TCG', ...names, period);
  assert.deepEqual(L.readCompareTypeLink(link), { format: 'TCG', names, period });
  assert.equal(link.includes('?period='), period !== 'all');
}
assert.deepEqual(L.readCompareTypeLink('OCG/Sky%20Striker|Branded'), { format: 'OCG', names: ['Sky Striker', 'Branded'], period: 'all' });
assert.equal(L.readCompareTypeLink('TCG/A|B?period=unknown').period, 'all');
// Legacy shared/portfolio links sometimes escaped the separator as well as each name.
assert.deepEqual(L.readCompareTypeLink('TCG/Angelechy%7CArs%20Magna%20Elfnote'), { format: 'TCG', names: ['Angelechy', 'Ars Magna Elfnote'], period: 'all' });
assert.deepEqual(L.readCompareTypeLink('TCG/A%7cB?period=30'), { format: 'TCG', names: ['A', 'B'], period: '30' });
assert.deepEqual(L.readCompareTypeLink('TCG/A%7CB|C'), { format: 'TCG', names: ['A|B', 'C'], period: 'all' });
assert.deepEqual(L.readCompareTypeLink('TCG/A%257CB%7CC'), { format: 'TCG', names: ['A%7CB', 'C'], period: 'all' });
assert.equal(L.readCompareTypeLink('TCG/A%7CB%7CC'), null); // ambiguous legacy separation
assert.equal(L.readCompareTypeLink('TCG/A|B|C'), null);
assert.equal(L.readCompareTypeLink('TCG/%XX|B'), null);
console.log('compare types: ok');
