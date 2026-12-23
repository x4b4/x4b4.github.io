const assert = require('node:assert/strict');
const { cardTextIndex, normalize } = require('../engine.js');
const index = cardTextIndex({
  1: 'If this card is Summoned: Draw 2 cards.',
  2: 'Discard a card; draw\n2 cards.',
  3: 'You can draw 1 card, then 2 cards.',
  4: null, 5: ' ', 6: 42,
  7: 'DÉCOY: Banish 1 monster.'
});
const match = phrase => [...index].filter(([,text]) => text.includes(normalize(phrase))).map(([id]) => id);
assert.deepEqual(match('DRAW 2 CARDS'), [1,2]);
assert.deepEqual(match('Summoned: draw'), [1]);
assert.deepEqual(match('decoy banish'), [7]);
assert.deepEqual(match('not present'), []);
assert.deepEqual([...index.keys()], [1,2,3,7]);
console.log('card text index: phrase, accents, punctuation, missing text passed');
