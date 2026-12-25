// Similar decks: shared key cards count, staples and thin evidence don't.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const map = ids => new Map(ids.map(id => [id, 3])), run = (from, n) => Array.from({ length: n }, (_, i) => from + i);
const deck = (main, extra = []) => ({ main: map(main), extra: map(extra), side: map([999]) });
// Half of the lists is enough; side cards, wrong sizes and one-offs aren't key.
const lists = [...Array(3).fill(deck(run(1, 14), [50])), ...Array(2).fill(deck([...run(1, 13), 77], [50])), deck([...run(1, 13), 88])];
assert.deepEqual([...L.keyCards([...lists, deck([500])])].sort((a, b) => a - b), [...run(1, 14), 50]);
assert.equal(L.keyCards(lists.slice(0, 4)), null);

const staples = [900, 901, 902, 903, 904, 905];
const keys = new Map([
  ['A', new Set([...run(1, 10), ...staples])],
  ['A Plus', new Set([...run(1, 8), 20, 21, ...staples])],
  ['A Lite', new Set([...run(1, 5), ...run(30, 5), ...staples])],
  ['Far', new Set([...run(1, 5), ...run(40, 10), ...staples])],
  ['Only staples', new Set([...run(60, 10), ...staples])],
  ...run(0, 20).map(i => ['Other ' + i, new Set(run(1000 + i * 10, 10))]),
]);
assert.deepEqual(L.similarDecks(keys, 'A'), [{ name: 'A Plus', shared: 8, of: 10 }, { name: 'A Lite', shared: 5, of: 10 }]);
assert.equal(L.similarDecks(keys, 'A', { limit: 1 }).length, 1);
assert.deepEqual(L.similarDecks(keys, 'Only staples'), []);
assert.deepEqual(L.similarDecks(keys, 'Too few lists'), []);
console.log('similar decks: ok');
