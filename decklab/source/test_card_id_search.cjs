const assert = require('node:assert/strict');
const { cardNameMatcher, normalize } = require('../engine.js');

const cards = [
  { id: 14558127, name: 'Ash Blossom & Joyous Spring' },
  { id: 46986414, name: 'Dark Magician' },
  { id: 84013237, name: 'Number 39: Utopia' },
  { id: 1234567, name: 'DÉCOY' }
].map(c => ({ ...c, norm: normalize(c.name) }));
const known = new Map(cards.map(c => [c.id, c]));
const aliases = { 14558128: 14558127, 99999999: 87654321, 46986414: 14558127 };
const match = value => cards.filter(cardNameMatcher(value, known, aliases)).map(c => c.id);
assert.deepEqual(match('14558127'), [14558127]);
assert.deepEqual(match(' 14558128 '), [14558127], 'an artwork ID resolves to the known canonical card');
assert.deepEqual(match('01234567'), [1234567], 'keep leading-zero passcodes usable');
assert.deepEqual(match('46986414'), [46986414], 'known canonical ID takes precedence over alias');
assert.deepEqual(match('99999999'), [], 'an alias must resolve to a known card');
assert.deepEqual(match('14558127x'), []);
assert.deepEqual(match('14558127.0'), []);
assert.deepEqual(match('39'), [84013237], 'unknown numeric query still searches names');
assert.deepEqual(match('Number 39'), [84013237]);
assert.deepEqual(match('dark MAGICIAN'), [46986414]);
assert.deepEqual(match('decoy'), [1234567]);
assert.deepEqual(match(''), cards.map(c => c.id));
assert.deepEqual(match('4294967296'), []);
console.log('card ID search: canonical, alias, leading zeros, name fallback and invalid IDs passed');
