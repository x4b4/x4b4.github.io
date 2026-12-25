const assert = require('node:assert/strict');
const { matchesCardLimit, isOcgOnly } = require('../engine.js');
for (let limit = 0; limit <= 3; limit++) {
  for (let value = 0; value <= 3; value++) assert.equal(matchesCardLimit(value, limit), value === limit);
  for (const unknown of [null, undefined, '', String(limit), NaN, -1, 4]) assert(!matchesCardLimit(unknown, limit));
}
for (const invalid of [null, undefined, '', '3', NaN, -1, 4, 2.5]) assert(!matchesCardLimit(invalid, invalid));
assert(isOcgOnly(null, 3, undefined));
assert(isOcgOnly(undefined, 0, 0));
assert(!isOcgOnly(3, 3, 0));
assert(!isOcgOnly(0, 3, 0), 'banned in the TCG still means released there');
assert(!isOcgOnly(null, null, 0), 'unknown in both formats');
assert(!isOcgOnly(null, 3, 1), 'a TCG deck played it');
console.log('Card limits: exact numeric restriction values, unknown excluded');
