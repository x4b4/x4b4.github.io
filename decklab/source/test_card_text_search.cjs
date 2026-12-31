const assert = require('node:assert/strict');
const { cardTextIndex, cardTextMatcher } = require('../engine.js');
const index = cardTextIndex({
  1: 'If this card is Summoned: Draw 2 cards.',
  2: 'Discard a card; draw\n2 cards.',
  3: 'You can draw 1 card, then 2 cards.',
  4: null, 5: ' ', 6: 42,
  7: 'DÉCOY: Banish 1 monster.',
  8: 'Banish a card. You can draw 2 cards.',
  9: 'Draw 2 cards; then banish a card.',
  10: 'Draw 2 cards; then banish a monster.'
});
const match = phrase => [...index].filter(([,text]) => cardTextMatcher(phrase)(text)).map(([id]) => id);
assert.deepEqual(match('DRAW 2 CARDS'), [1,2,8,9,10]);
assert.deepEqual(match('Summoned: draw'), [1]);
assert.deepEqual(match('decoy banish'), [7]);
assert.deepEqual(match('not present'), []);
assert.deepEqual(match('banish a card + draw 2 cards'), [8,9]);
assert.deepEqual(match('draw 2 cards + BANISH A CARD'), [8,9]);
assert.deepEqual(match('banish a card + draw 2 cards + no match'), []);
for (const invalid of ['banish +', '+ banish', 'banish + + draw', 'banish + !!!', '+', '!!!'])
  assert.deepEqual(match(invalid), [], invalid);
assert.deepEqual([...index.keys()], [1,2,3,7,8,9,10]);
console.log('card text index: phrase, accents, punctuation, missing text passed');
