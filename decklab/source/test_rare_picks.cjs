// "Rare picks that did well" on a deck type page: unusual Main Deck cards in Top 4 lists.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const deck = (id, placement, main = [], side = []) => ({ id, placement, main: new Map([[1, 3], ...main]), extra: new Map(), side: new Map(side) });
const plain = (from, n) => Array.from({ length: n }, (_, i) => deck(from + i, 'Top 16'));
const RARE = 2, ONCE = 3, SIDED = 4, COMMON = 5, WEAK = 6;
const lists = [
  deck(100, 'Top 4', [[RARE, 2], [COMMON, 3]]),
  deck(101, 'Winner', [[RARE, 3], [ONCE, 1], [COMMON, 3]], [[SIDED, 3]]),
  deck(102, 'Top 8', [[WEAK, 3], [COMMON, 3]]),
  ...plain(200, 37),
];
const got = L.rarePicks(lists, String);
// Once per card, from its best finish. One copy, the Side Deck, a common card and a Top 8 don't count.
assert.deepEqual(got.map(r => [r.id, r.copies, r.lists, r.deck.id]), [[RARE, 3, 2, 101]]);
// The same card counts its Side Deck use, so a popular side card isn't rare.
const sided = [deck(1, 'Winner', [[RARE, 2]]), ...Array.from({ length: 39 }, (_, i) => deck(2 + i, 'Top 16', [], i < 5 ? [[RARE, 2]] : []))];
assert.deepEqual(L.rarePicks(sided, String), []);
// Too few lists says nothing, and a label that isn't a finish doesn't count.
assert.deepEqual(L.rarePicks(lists.slice(0, 19), String), []);
assert.deepEqual(L.rarePicks([deck(1, 'Day 2', [[RARE, 3]]), ...plain(2, 39)], String), []);
// Best finish first, then newest, five at most.
const many = [deck(1, 'Top 4', [[11, 2], [12, 2]]), deck(2, 'Runner-Up', [[13, 2]]), deck(3, 'Winner', [[14, 2]]), deck(4, 'Top 4', [[15, 2], [16, 2]]), ...plain(5, 36)];
assert.deepEqual(L.rarePicks(many, String).map(r => r.id), [14, 13, 11, 12, 15]);
console.log('rare picks: ok');
