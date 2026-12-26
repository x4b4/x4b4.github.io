const assert = require('node:assert/strict');
const L = require('../engine.js');
const deck = (main, extra, side, age = 0) => ({ main: new Map(main), extra: new Map(extra), side: new Map(side), event: { format: 'TCG', date: age ? '2026-11-10' : '2026-12-20' } });
const decks = [
  deck([[1, 3], [2, 1]], [[9, 1]], [[3, 2]]),
  deck([[1, 1], [2, 3]], [], [[1, 2], [3, 3]]),
  deck([[2, 3]], [], [[4, 3]])
];
const ids = section => L.mostPlayed(decks, section).ranked.map(([id]) => id);

// A card in two sections of one deck counts once in total, with all of its copies.
assert.deepEqual([...L.mostPlayed(decks).seen].sort((a, b) => a[0] - b[0]), [[1, 2], [2, 3], [3, 2], [4, 1], [9, 1]]);
assert.deepEqual(ids(), [2, 1, 3, 4, 9]); // 1 has six copies, 3 has five
assert.deepEqual(ids('main'), [2, 1]);
assert.deepEqual(ids('side'), [3, 4, 1]);
assert.deepEqual(ids('extra'), [9]);
assert.equal(L.mostPlayed(decks, 'extra').seen.get(9), 1);
assert.equal(L.mostPlayed(decks, 'extra').total, 3);
assert.deepEqual(L.mostPlayed(decks, 'side').seen.get(1), 1);
assert.equal(L.mostPlayed(decks, 'side').total, 3, 'a share is of every deck, not only those that side the card');
assert.deepEqual(L.mostPlayed([], 'side'), { total: 0, seen: new Map(), ranked: [] });

// Rising and falling follow the section too: card 5 moved from Main to Side.
const moved = [...Array(10)].flatMap(() => [deck([[5, 1]], [], [], 1), deck([[6, 1]], [], [[5, 1]])]);
const trend = section => L.cardTrends(moved, d => d.event, '2026-12-22', 'TCG', section).get(5)?.change;
assert.equal(trend('side'), 1);
assert.equal(trend('main'), -1);
assert.equal(trend(), undefined);
const extraMoves = [...Array(10)].flatMap(() => [deck([], [[9, 1]], [], 1), deck([[9, 1]], [[10, 1]], [])]);
const extraTrends = L.cardTrends(extraMoves, d => d.event, '2026-12-22', 'TCG', 'extra');
assert.equal(extraTrends.get(9).change, -1);
assert.equal(extraTrends.get(10).change, 1);

// Deck types: each name counts once however many lists it has, by section, and unnamed decks don't count.
const named = (archetype, ...parts) => ({ ...deck(...parts), archetype });
const spread = [named('A', [[1, 3]], [], [[2, 1]]), named('A', [[1, 3]], [], []), named('B', [[2, 3]], [], []), named('Unknown', [[1, 1]], [], []), named('', [[1, 1]], [], [])];
assert.deepEqual([...L.deckTypesPlaying(spread)], [[1, 1], [2, 2]]);
assert.deepEqual([...L.deckTypesPlaying(spread, 'side')], [[2, 1]]);
const extraSpread = [named('A', [], [[9, 1]], []), named('A', [[10, 1]], [[9, 2]], []), named('B', [[9, 1]], [[10, 1]], []), named('Unknown', [], [[10, 1]], [])];
assert.deepEqual([...L.deckTypesPlaying(extraSpread, 'extra')], [[9, 1], [10, 1]]);

console.log('most played cards by deck section: exact decks, tie breaks and trends');
