// "Copy link" on Card Search: a link holds the search, and a link from anyone else can't break the page.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const fresh = { fmt: 'TCG', q: '', searchIn: 'Name', kind: 'All cards', sort: 'Most played', section: 'all', attribute: '', race: '', scale: '', atk: '', def: '', limit: '', pointsCap: '' };
const choices = { fmt: ['TCG', 'OCG', 'Genesys'], searchIn: ['Name', 'Card text'], kind: ['Monsters'], sort: ['Price: low to high', 'Name A–Z', 'Most played · 30 days'], section: ['all', 'main', 'extra', 'side'], attribute: ['DARK'], race: ['Dragon'], scale: ['Level 4'], atk: ['0', '3000', 'max:1500'], def: ['0', '2500', 'min:1000'], limit: ['1', 'ocg'], pointsCap: ['10'] };
const trip = search => L.readCardSearch(L.cardSearchLink({ ...fresh, ...search }), choices);
assert.equal(L.cardSearchLink(fresh), '');
assert.equal(L.cardSearchLink({ fmt: 'OCG', q: '' }), 'fmt=OCG'); // Card type and sort are unset until someone picks one.
for (const search of [{ q: 'draw 2 & "50%" #1/2 + é', searchIn: 'Card text' }, { kind: 'Monsters', sort: 'Name A–Z', section: 'side', attribute: 'DARK', race: 'Dragon', scale: 'Level 4', atk: '0', def: '2500', limit: '1' }, { fmt: 'Genesys', pointsCap: '10', atk: '3000', def: '0' }, { fmt: 'OCG', section: 'extra', sort: 'Name A–Z' }, { fmt: 'Genesys', section: 'extra', sort: 'Most played · 30 days', pointsCap: '10' }])
  assert.deepEqual(trip(search), { ...fresh, ...search });
// A filter left over from another format isn't part of what's on screen.
assert.deepEqual(trip({ fmt: 'Genesys', limit: '1', pointsCap: '10' }), { ...fresh, fmt: 'Genesys', pointsCap: '10' });
assert.deepEqual(trip({ fmt: 'OCG', limit: 'ocg', pointsCap: '10' }), { ...fresh, fmt: 'OCG', limit: 'ocg' });
for (const bad of ['', 'hello', '%E0%A4%A', 'fmt=Nope&race=<img>', '__proto__=1&constructor=2', 'page=9&monsterFiltersOpen=1']) assert.equal(L.readCardSearch(bad, choices), null, bad);
assert.deepEqual(L.readCardSearch('fmt=Nope&sort=Name A–Z', choices), { ...fresh, sort: 'Name A–Z' });
assert.equal(L.readCardSearch('atk=0&def=2500', choices).atk, '0');
assert.equal(L.readCardSearch('atk=NaN&def=-1', choices), null);
assert.deepEqual(trip({atk:'max:1500',def:'min:1000'}), {...fresh,atk:'max:1500',def:'min:1000'});
assert.equal(L.readCardSearch('atk=max:999999999&def=min:-1', choices), null);
assert.equal(L.readCardSearch('q=' + 'x'.repeat(500), choices).q.length, 128);
console.log('card search link: ok');
