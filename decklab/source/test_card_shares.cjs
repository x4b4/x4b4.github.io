// Shares on a deck type page: counted from the same lists as its sample deck, and quiet when evidence is thin.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const CORE = Array.from({ length: 13 }, (_, i) => 100 + i), FLEX = 1, RARE = 2, BANNED = 3, SIDE = 4;
const deck = (extraMain, side = []) => ({ main: new Map([...CORE.map(id => [id, 3]), [99, 1], ...extraMain.map(id => [id, 1])]), extra: new Map([[50, 1]]), side: new Map(side.map(id => [id, 2])) });
const decks = [...Array.from({ length: 4 }, () => deck([FLEX, BANNED], [SIDE])), deck([RARE], [SIDE]), ...Array.from({ length: 5 }, () => deck([]))];
const cap = id => id === BANNED ? 0 : 3, sample = L.sampleDeck(decks, cap, String);
const use = L.cardShares(decks, sample, cap, String);
assert.equal(use.shares.main.get(CORE[0]), 1);
assert.equal(use.shares.main.get(FLEX), .4);
assert.equal(use.shares.extra.get(50), 1);
// Everything common is in the sample or listed beside it; a one-off and a banned card are neither.
for (const c of use.others) assert.ok(!sample.main.has(c.id) && c.usage >= .2);
assert.ok(sample.main.has(FLEX) || use.others.some(c => c.id === FLEX));
assert.ok(!use.others.some(c => c.id === RARE || c.id === BANNED));
assert.deepEqual(use.side.map(c => [c.id, c.usage, c.typical]), [[SIDE, .5, 2]]);
// Lists of the wrong size don't count, like in the sample deck.
const partial = { main: new Map([[7, 3]]), extra: new Map(), side: new Map() };
assert.equal(L.cardShares([...decks, partial], sample, cap, String).shares.main.get(CORE[0]), 1);
assert.equal(L.cardShares(decks.slice(0, 4), L.sampleDeck(decks.slice(0, 4), cap, String), cap, String), null);
assert.equal(L.cardShares([partial], null, cap, String), null);
// The limit keeps the most played.
const wide = Array.from({ length: 5 }, () => ({ main: new Map(Array.from({ length: 40 }, (_, i) => [i + 1, 1])), extra: new Map(), side: new Map(Array.from({ length: 15 }, (_, i) => [i + 1, 1])) }));
assert.equal(L.cardShares(wide, L.sampleDeck(wide, cap, String), cap, String).side.length, 10);
// Copies: how the same lists split between one, two and three.
const mixed = [3, 3, 2, 1, 0].map(n => ({ main: new Map([...CORE.map(id => [id, 3]), [99, 1], ...(n ? [[FLEX, n]] : [])]), extra: new Map(), side: new Map() }));
const { copies, shares } = L.cardShares(mixed, L.sampleDeck(mixed, cap, String), cap, String), near = (a, b) => a.forEach((x, i) => assert.ok(Math.abs(x - b[i]) < 1e-9, `${a}`));
near(copies.main.get(FLEX), [.2, .2, .4]); near(copies.main.get(CORE[0]), [0, 0, 1]); near([copies.main.get(FLEX).reduce((a, b) => a + b)], [shares.main.get(FLEX)]);
console.log('card shares: ok');
