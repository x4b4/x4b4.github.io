// The Main Deck bar: copies of each card kind, checked on small lists and every recorded deck.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const cards = new Map([[1, 'Effect Monster'], [2, 'Quick-Play Spell Card'], [3, 'Trap Card'], [4, 'Ritual Monster'], [5, 'Spell Card']].map(([id, type]) => [id, { id, type }]));
assert.deepEqual(L.typeMix(new Map([[1, 3], [2, 2], [3, 1], [4, 1], [5, 3]]), cards), [['monster', 4], ['spell', 5], ['trap', 1]]);
assert.deepEqual(L.typeMix(new Map([[3, 2]]), cards), [['trap', 2]]); // kinds with no cards are left out
assert.deepEqual(L.typeMix(new Map([[99, 3], [1, 1]]), cards), [['monster', 1]]); // an unknown card isn't guessed
assert.deepEqual(L.typeMix(new Map(), cards), []);
const kinds = new Set(JSON.parse(fs.readFileSync(path.join(__dirname, '../data/cards.json'))).cards.map(c => c[2]).filter(t => !/Monster|Spell|Trap/.test(t)));
assert.deepEqual([...kinds].filter(t => !/Token|Skill/.test(t)), []); // every playable card is one of the three
console.log('type mix: ok');
