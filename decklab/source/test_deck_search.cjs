const assert = require('node:assert/strict');
const L = require('../engine.js');
const cards = new Map([[11111111, {id:11111111, norm:'ash blossom joyous spring'}], [22222222, {id:22222222, norm:'number 39 utopia'}], [33333333, {id:33333333, norm:'cosmic cyclone'}]]);
const deck = (search, main=[], extra=[], side=[]) => ({search, main:new Map(main.map(id=>[id,1])), extra:new Map(extra.map(id=>[id,1])), side:new Map(side.map(id=>[id,1]))});
const ds = [
  deck('alice deck a regional',[11111111]),
  deck('bob deck b regional',[],[22222222]),
  deck('carol deck c ycs',[],[],[33333333]),
  deck('dan unknown local',[99999999])
];
const match = q => ds.filter(L.deckSearchMatcher(q, cards, {44444444:22222222}));
assert.deepEqual(match('  Ásh Blossom '), [ds[0]]);
assert.deepEqual(match('39'), [ds[1]]);
assert.deepEqual(match('44444444'), [ds[1]]);
assert.deepEqual(match('33333333'), [ds[2]]);
assert.deepEqual(match('COSMIC Cyclone'), [ds[2]]);
assert.deepEqual(match('regional'), ds.slice(0,2));
assert.deepEqual(match('Dan'), [ds[3]]);
assert.deepEqual(match('99999999'), []);
assert.deepEqual(match('  '), ds);
console.log('deck search: ok');
