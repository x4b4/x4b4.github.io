// Decks you can build: counting owned cards, what a deck still needs, and the order decks are listed in.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const map = o => new Map(Object.entries(o).map(([k, n]) => [+k, n]));
const deck = (id, main, extra = {}, archetype = 'A', side = {}) => ({ id, archetype, main: map(main), extra: map(extra), side: map(side) });

const cards = new Map([[1, { name: 'One', type: 'Effect Monster' }], [2, { name: '7 Two', type: 'Spell Card' }], [3, { name: 'Three', type: 'Link Monster' }]]);
const names = new Map([...cards].map(([id, c]) => [L.normalize(c.name), id]));
const list = L.parseDeck('3 One\n2 7 Two\nThree\nSide Deck\n1 One\n2 Nope', cards, {}, names);
assert.deepEqual(L.copiesOwned(list), map({ 1: 4, 2: 2, 3: 1 }));
assert.deepEqual(list.unknown, ['2 Nope']);

const long = Array(4000).fill('1 One').join('\n');
assert.equal(L.parseDeck(long, cards, {}, names).unknown.length, 1);
assert.deepEqual(L.copiesOwned(L.parseDeck(long, cards, {}, names, 200000)), map({ 1: 4000 }));

const a = map({ 1: 1, 2: 3 });
assert.deepEqual(L.mergeOwned(a, map({ 1: 2, 2: 1, 3: 1 })), map({ 1: 2, 2: 3, 3: 1 }));
assert.deepEqual(a, map({ 1: 1, 2: 3 }), 'the list it started from is unchanged');

const own = map({ 1: 38, 9: 1 });
assert.deepEqual(L.neededCards(own, deck(1, { 1: 38, 2: 2 }, { 3: 1 }, 'A', { 4: 3 })), map({ 2: 2, 3: 1 }));
assert.equal(L.neededCards(own, deck(1, { 1: 38 })).size, 0);
assert.deepEqual(L.neededCards(map({1: 1}), deck(2, {1: 2}, {1: 2})), map({1: 3}), 'counts are combined across main and extra before subtracting owned copies');
assert.equal(L.missingCardText(map({3: 2, 1: 1, 2: 3}), cards), '3 7 Two\n1 One\n2 Three\n');
assert.equal(L.missingCardText(new Map(), cards), null);
assert.equal(L.missingCardText(map({1: 2, 99: 1}), cards), null);
assert.equal(L.missingCardText(map({1: -1}), cards), null);
assert.equal(L.missingCardText(map({1: 1.5}), cards), null);
assert.equal(L.missingCardText(map({1: 1}), new Map([[1, {name: 'Bad\nname'}]])), null);

const found = L.buildableDecks(own, [
  deck(1, { 1: 38, 2: 2 }), deck(2, { 1: 38, 2: 1, 9: 1 }), deck(3, { 1: 38, 5: 1, 9: 1 }), // same type: fewest needed, then newest
  deck(4, { 1: 30, 2: 10 }, {}, 'B'), deck(5, { 1: 9, 2: 31 }, {}, 'C'), deck(6, { 1: 10, 2: 30 }, {}, 'D'),
  deck(7, { 1: 38 }, {}, 'E'), // not a full deck
  deck(8, { 1: 38, 2: 2 }, {}, 'Unknown'), deck(9, { 1: 38, 9: 1, 1.5: 1 }, {}, 'Unknown'),
]);
assert.deepEqual(found.map(f => [f.deck.id, f.left]), [[9, 1], [3, 1], [8, 2], [4, 10], [6, 30]]);
assert.deepEqual(L.buildableDecks(new Map(), [deck(1, { 1: 40 })]), []);
console.log('owned cards: ok');
