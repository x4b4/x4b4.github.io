// Personal deck storage was retired by the owner. The public engine must not expose it.
const assert = require('node:assert/strict'), L = require('../engine.js');
for (const helper of ['readDecks', 'saveDeck', 'freeName']) assert.equal(Object.hasOwn(L, helper), false, helper);
console.log('Retired personal storage helpers absent.');
