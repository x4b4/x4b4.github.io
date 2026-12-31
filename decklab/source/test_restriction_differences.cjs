const assert = require('node:assert/strict');
const L = require('../engine.js');
const a = new Map([[1, 0], [2, 1], [3, 2], [4, 0]]);
const b = new Map([[1, 1], [2, 1], [3, 0], [5, 2]]);
assert.deepEqual([...L.restrictionDifferences(a, b)], [[1, 1], [3, 0], [4, null], [5, 2]]);
assert.deepEqual([...L.restrictionDifferences(b, a)], [[1, 0], [3, 2], [5, null], [4, 0]]);
assert.deepEqual([...L.restrictionDifferences(a, a)], []);
assert.deepEqual([...a], [[1, 0], [2, 1], [3, 2], [4, 0]]);
for (const invalid of [null, undefined, {}, new Map(), new Map([[1, 3]]), new Map([[1, null]]), new Map([[1, '0']]), new Map([[0, 0]]), new Map([[1.5, 1]])]) {
  assert.equal(L.restrictionDifferences(a, invalid), null);
  assert.equal(L.restrictionDifferences(invalid, b), null);
}
const lists = require('../data/format_lists.json').formats;
const tcg = new Map(lists.TCG.rows), ocg = new Map(lists.OCG.rows);
for (const [from, to] of [[tcg, ocg], [ocg, tcg]]) {
  const actual = L.restrictionDifferences(from, to);
  const expected = [...new Set([...from.keys(), ...to.keys()])].filter(id => from.get(id) !== to.get(id));
  assert.equal(actual.size, expected.length);
  for (const id of expected) assert.equal(actual.get(id), to.has(id) ? to.get(id) : null);
}
console.log('explicit restriction vector differences: ok');
