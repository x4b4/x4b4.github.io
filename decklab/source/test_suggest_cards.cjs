// Personal draft suggestions are retired; the site only shows recorded-list observations.
const assert = require('node:assert/strict'), L = require('../engine.js');
assert.equal(Object.hasOwn(L, 'suggestCards'), false);
assert.equal(typeof L.playedWith, 'function');
assert.equal(typeof L.cardShares, 'function');
console.log('Retired personal suggestions absent; research helpers retained.');
