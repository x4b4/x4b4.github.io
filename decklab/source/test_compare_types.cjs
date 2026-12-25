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
console.log('compare types: ok');
