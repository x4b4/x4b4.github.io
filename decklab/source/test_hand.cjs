// Opening hands: a shuffle keeps every copy and favors no order.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const main = new Map([[1, 3], [2, 1], [3, 2]]);
for (let i = 0; i < 50; i++) assert.deepEqual(L.shuffled(main).sort(), [1, 1, 1, 2, 3, 3]);
assert.deepEqual([...main], [[1, 3], [2, 1], [3, 2]]); // the deck itself isn't changed
assert.deepEqual(L.shuffled(new Map()), []);
// Every order of three cards comes from exactly one path through the shuffle, so all six are equally likely.
const orders = new Set();
for (const a of [0, .34, .67]) for (const b of [0, .5]) { const r = [a, b]; orders.add(L.shuffled(new Map([[1, 1], [2, 1], [3, 1]]), () => r.shift()).join()); }
assert.equal(orders.size, 6);
assert.deepEqual(L.shuffled(new Map([[1, 1], [2, 1]]), () => .999999), [1, 2]);
console.log('opening hand: ok');
