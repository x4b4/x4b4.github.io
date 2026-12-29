const assert = require('node:assert/strict');
const L = require('../engine.js');
const fresh = { query: '', cutoff: 0, section: '' };
const read = (q, cuts = [4, 16, 32], cards = true) => L.readEventResultLink(q, cuts, cards);
assert.equal(L.eventResultLink('', 0, ''), '');
assert.equal(L.eventResultLink('   ', 0, ''), '');
for (const [query, cutoff, section] of [
  ['éclair & + # % / "50%"', 16, 'extra'], ['', 4, ''], ['', 0, 'all'], ['Funny Dark Rabbit', 0, 'side'],
]) assert.deepEqual(read(L.eventResultLink(query, cutoff, section)), { query, cutoff, section });
assert.deepEqual(read('q=%26amp%3B&finish=4&section=main'), {query: '&amp;', cutoff: 4, section: 'main'});
assert.deepEqual(read('finish=04&section=%3Cimg%3E&__proto__=bad'), fresh);
assert.deepEqual(read('q=needle&finish=8&section=main', [], false), {...fresh, query: 'needle'});
assert.equal(read('q=' + 'x'.repeat(500)).query.length, 128);
assert.equal(read(L.eventResultLink('x'.repeat(500), 0, '')).query.length, 128);
console.log('event result links: ok');
