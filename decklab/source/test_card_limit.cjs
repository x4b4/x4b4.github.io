const assert = require('node:assert/strict');
const { matchesCardLimit } = require('../engine.js');
for (let limit = 0; limit <= 3; limit++) {
  for (let value = 0; value <= 3; value++) assert.equal(matchesCardLimit(value, limit), value === limit);
  for (const unknown of [null, undefined, '', String(limit), NaN, -1, 4]) assert(!matchesCardLimit(unknown, limit));
}
for (const invalid of [null, undefined, '', '3', NaN, -1, 4, 2.5]) assert(!matchesCardLimit(invalid, invalid));
console.log('Card limits: exact numeric restriction values, unknown excluded');
