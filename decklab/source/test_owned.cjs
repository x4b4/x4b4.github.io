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
const prices = new Map([[1, {price: 2}], [2, {price: 10}], [3, {price: 1.25}], [4, {price: 3}], [5, {price: 0}], [6, {price: -1}], [7, {price: '3'}]]);
assert.equal(L.missingCardPrice(map({2: 2, 3: 3}), prices), 23.75);
assert.equal(L.missingCardPrice(new Map(), prices), 0);
for (const id of [5, 6, 7, 8]) assert.equal(L.missingCardPrice(map({2: 2, [id]: 1}), prices), null);
assert.equal(L.missingCardPrice(map({2: 1.5}), prices), null);
const candidates = [
  deck(10, {1: 39, 2: 1}, {}, 'A'), // one expensive missing copy
  deck(11, {1: 38, 3: 2}, {}, 'A', {2: 3}), // two cheap copies, no side costs
  deck(12, {1: 39, 4: 1}, {}, 'B'),
  deck(13, {1: 39, 5: 1}, {}, 'C'), // unknown cost
  deck(14, {1: 40}, {}, 'D'), // already owned, zero cost
  deck(15, {1: 39, 3: 1}, {3: 1}, 'E'), // count copies across sections
  deck(16, {1: 38, 3: 2}, {}, 'A'), // tie: newer recorded list wins
  deck(17, {1: 39, 4: 1}, {}, 'F'), // tie: newer recorded list wins
  deck(18, {1: 8, 3: 32}, {}, 'G'), // less than 25% owned
];
const collection = map({1: 40});
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices).map(x => x.deck.id), [14,17,13,12,10,15], 'default remains fewest missing cards');
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices, 'price').map(x => [x.deck.id, x.left, x.price]), [[14,0,0],[16,2,2.5],[15,2,2.5],[17,1,3],[12,1,3],[13,1,null]], 'choose cheapest list within archetype and put unknown estimates last');
// A cap must be applied before choosing a representative for each type.
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices, '', 3).map(x => [x.deck.id, x.left, x.price]), [[14,0,0],[17,1,3],[12,1,3],[16,2,2.5],[15,2,2.5]]);
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices, 'price', 2.5).map(x => [x.deck.id, x.price]), [[14,0],[16,2.5],[15,2.5]]);
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices, '', 0).map(x => x.deck.id), [14], 'zero means own every needed copy, not no limit');
assert.deepEqual(L.buildableDecks(collection, candidates, .25, prices, '', 200).map(x => x.deck.id), [14,17,12,10,15], 'unknown cost stays excluded even for large cap');
assert.deepEqual(collection, map({1: 40}));
console.log('owned cards: ok');
