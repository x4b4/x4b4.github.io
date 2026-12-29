// Owned-card planning is retired; the read-only parser still handles the same fixture input and limits.
const assert = require('node:assert/strict');
const L = require('../engine.js');
for (const helper of ['copiesOwned', 'mergeOwned', 'neededCards', 'missingCardText', 'missingCardPrice', 'buildableDecks'])
  assert.equal(Object.hasOwn(L, helper), false, helper);
const cards = new Map([[1, { name: 'One', type: 'Effect Monster' }], [2, { name: '7 Two', type: 'Spell Card' }], [3, { name: 'Three', type: 'Link Monster' }]]);
const names = new Map([...cards].map(([id, c]) => [L.normalize(c.name), id]));
const list = L.parseDeck('3 One\n2 7 Two\nThree\nSide Deck\n1 One\n2 Nope', cards, {}, names);
assert.deepEqual([...list.main], [[1, 3], [2, 2]]);
assert.deepEqual([...list.extra], [[3, 1]]);
assert.deepEqual([...list.side], [[1, 1]]);
assert.deepEqual(list.unknown, ['2 Nope']);
const long = Array(4000).fill('1 One').join('\n');
assert.equal(L.parseDeck(long, cards, {}, names).unknown.length, 1);
const parsed = L.parseDeck(long, cards, {}, names, 200000);
assert.deepEqual([...parsed.main], [[1, 4000]]);
assert.deepEqual(parsed.unknown, []);
console.log('Read-only input limits and retired owned-card helpers passed.');
