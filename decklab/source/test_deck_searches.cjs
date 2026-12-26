// Searches on a deck type page: which of a deck's cards add which others.
const assert = require('node:assert/strict');
const L = require('../engine.js');

const card = (id, name, type, race) => ({ id, name, type, race, attribute: 'DARK', level: 4, atk: 0, def: 0 });
const cards = [card(1, 'Toon Table', 'Spell Card', 'Normal'), card(2, 'Toon World', 'Spell Card', 'Continuous'), card(3, 'World Finder', 'Effect Monster', 'Warrior'),
  card(4, 'Toon Boss', 'Fusion Monster', 'Fiend'), card(5, 'Toon Outsider', 'Effect Monster', 'Beast'), card(6, 'Lone Spell', 'Spell Card', 'Normal')];
const finder = L.cardFinder(cards, {
  1: 'Add 1 "Toon" card from your Deck to your hand.', 3: 'Add 1 "Toon World" from your Deck to your hand.', 4: 'Add 1 "Toon" card from your Deck to your hand.', 6: 'Add 1 "Missing" from your Deck to your hand.'
});
assert.deepEqual(L.deckSearches(finder, [3, 1, 2, 4, 6]), [{ id: 3, adds: [2] }, { id: 1, adds: [2] }, { id: 4, adds: [1, 2] }],
  'in deck order, without itself, the Extra Deck as a target, or cards the deck does not play');
assert.deepEqual(L.deckSearches(finder, [3, 3, 2, 2]), [{ id: 3, adds: [2] }], 'a card in two sections counts once');
assert.deepEqual(L.deckSearches(finder, []), []); assert.deepEqual(L.deckSearches(finder, [2, 99]), []);

// The real catalog.
const real = require('../data/cards.json').cards.map(([id, name, type, race, attribute, level, atk, def]) => ({ id, name, type, race, attribute, level, atk, def }));
const all = L.cardFinder(real, require('../data/text.json')), id = new Map(real.map(c => [c.name, c.id]));
const deck = ["Magician's Rod", 'Dark Magical Circle', 'Dark Magician', 'Illusion of Chaos', 'Pot of Greed'].map(n => id.get(n)), found = new Map(L.deckSearches(all, deck).map(r => [r.id, r.adds]));
assert.ok(found.get(id.get("Magician's Rod")).includes(id.get('Dark Magical Circle')) && found.get(id.get('Illusion of Chaos')).includes(id.get('Dark Magician')));
assert.ok(!found.has(id.get('Pot of Greed')));
console.log('Deck searches pass');
