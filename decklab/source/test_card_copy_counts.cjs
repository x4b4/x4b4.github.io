const assert = require('node:assert/strict');
const L = require('../engine.js');
// One deck using a card in two sections contributes one total observation.
const deck = (main, extra, side) => ({
  main: new Map(main), extra: new Map(extra), side: new Map(side)
});
const id = 12;
const decks = [
  deck([[id, 1]], [], [[id, 2]]),
  deck([[id, 2]], [], []),
  deck([[id, 3]], [], []),
  deck([[99, 2]], [[id, 1]], []),
  deck([], [], [[id, 1]]),
  deck([], [], [[id, 15]]),
  deck([[99, 1]], [], [])
];
assert.deepEqual(L.cardCopyCounts(id, decks), [[1, 2], [2, 1], [3, 2], [15, 1]]);
assert.deepEqual(L.cardCopyCounts(id, decks, 'main'), [[1, 1], [2, 1], [3, 1]]);
assert.deepEqual(L.cardCopyCounts(id, decks, 'extra'), [[1, 1]]);
assert.deepEqual(L.cardCopyCounts(id, decks, 'side'), [[1, 1], [2, 1], [15, 1]]);
assert.deepEqual(L.cardCopyCounts(id, []), []);
assert.deepEqual(L.cardCopyCounts(100, decks), []);
assert.deepEqual(L.cardCopyCounts(id, decks.slice(6), 'main'), []);
assert.deepEqual(decks.filter(d => L.recordedCardCopies(id, d) === 3), [decks[0], decks[2]]);
assert.deepEqual(decks.filter(d => L.recordedCardCopies(id, d, 'side') === 2), [decks[0]]);
assert.equal(L.recordedCardCopies(id, decks[5], 'side'), 15);
assert.equal(L.recordedCardCopies(id, decks[6]), 0);
console.log('recorded card-copy distribution: exact section and total counts, including unusual recorded copies');
