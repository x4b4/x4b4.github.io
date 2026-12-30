const assert = require('node:assert/strict');
const L = require('../engine.js');
const fresh = { view: 'cards', period: 'all', sort: '', q: '', finish: '', legal: false, page: 0 };
const choices = { view: ['cards', 'copies', 'searches', 'price'], period: ['all', '30', '90', 'list'], sort: ['', 'wins', 'price'],
  finish: ['Winner', 'Runner-Up', 'Top 8'], query: true, legal: true };
const read = (text, opts = choices) => L.readTypeResearchLink(text, opts);
assert.equal(L.typeResearchLink(fresh), '');
assert.equal(L.typeResearchLink({ ...fresh, q: '  ' }), '');
for (const state of [
  {...fresh, view: 'copies', period: '90', sort: 'wins', q: 'éclair & + # % / "50%"', finish: 'Top 8', legal: true, page: 1},
  {...fresh, view: 'searches', period: 'list', page: 2}, {...fresh, view: 'price', period: '30', sort: 'price', finish: 'Winner'},
]) assert.deepEqual(read(L.typeResearchLink(state)), state);
assert.equal(L.typeResearchLink({...fresh, page: 1}), 'page=2');
assert.equal(read('page=10000').page, 9999);
for (const value of ['00', '02', '1.1', '-1', '0', '2e2', '10001', 'Infinity', '99999999999999999999']) assert.equal(read('page=' + value).page, 0, value);
assert.equal(read('q=' + 'x'.repeat(500)).q.length, 128);
assert.equal(read(L.typeResearchLink({...fresh, q: 'x'.repeat(500)})).q.length, 128);
assert.deepEqual(read('view=__proto__&period=666&sort=bad&finish=%3Cimg%3E&legal=true&page=0&__proto__=bad'), fresh);
const limited = {view: ['cards'], period: ['all'], sort: [''], finish: [], query: false, legal: false};
assert.deepEqual(read('view=price&period=list&sort=price&q=needle&finish=Top+8&legal=1', limited), fresh);
assert.deepEqual(read('q=%253Cimg%253E'), {...fresh, q: '%3Cimg%3E'});
assert.equal(L.typeResearchLink({view: 'bad', period: 'bad', sort: 'bad', finish: 'bad', legal: '1', page: -1}), '');
console.log('deck type research links: ok');
