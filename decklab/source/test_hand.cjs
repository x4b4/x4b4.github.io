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

// Draws without replacement: compare with exact combinations for every small deck.
function choose(n,k) {
  if (k > n) return 0;
  let result=1;
  for(let i=1;i<=k;i++) result=result*(n-i+1)/i;
  return result;
}
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-12,`${a} vs ${b}`);
for(let total=0;total<=20;total++) for(let copies=0;copies<=total;copies++)
  for(let draws=0;draws<=total;draws++)
    close(L.openingChance(total,copies,draws), 1-choose(total-copies,draws)/choose(total,draws));
close(L.openingChance(40,3,5),1-choose(37,5)/choose(40,5));
close(L.openingChance(40,3,6),1-choose(37,6)/choose(40,6));
for(const args of [[-1,0,0],[5,6,1],[5,1,6],[5,-1,1],[5,1,-1],[5,.5,1],[NaN,1,1]])
  assert.equal(L.openingChance(...args),null);
console.log('opening odds: exact fixtures passed');
