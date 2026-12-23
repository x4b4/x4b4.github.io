// Saved decks: damaged storage loses only its bad entries, and names stay unique.
const assert = require('node:assert/strict'), L = require('../engine.js');
const a = { name: 'A', q: '3 Ash', fmt: 'TCG' }, b = { name: 'B', q: '1 Ash', fmt: 'Genesys' };
for (const raw of [null, undefined, '', '{', '{}', '"x"', '[null,1,[],{}]']) assert.deepEqual(L.readDecks(raw), []);
assert.deepEqual(L.readDecks(JSON.stringify([a, { ...a, q: 'other' }, { ...b, extra: 1 }, { ...a, name: ' ' }, { ...a, name: 'x'.repeat(41) },
  { ...a, name: 'C', q: ' ' }, { ...a, name: 'D', q: 'x'.repeat(20001) }, { ...a, name: 'E', fmt: 'Speed' }])), [a, b]);
assert.deepEqual(L.saveDeck([a, b], { ...b, q: '2 Ash' }), [{ ...b, q: '2 Ash' }, a], 'same name replaces, newest first');
assert.deepEqual(L.saveDeck([], a), [a]);
assert.equal(L.freeName('A', []), 'A');
assert.equal(L.freeName('A', [a, { name: 'A 2' }]), 'A 3');
assert.equal(L.freeName('  ', []), 'My deck');
assert.ok(L.freeName('x'.repeat(60), [{ name: 'x'.repeat(36) }]).length <= 40);
console.log('Saved deck fixtures passed.');
