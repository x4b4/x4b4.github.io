// Followed deck types: damaged storage loses only its bad entries, and following twice stops.
const assert = require('node:assert/strict'), L = require('../engine.js');
const a = { key: 'TCG/Branded', seen: 5 }, b = { key: 'Genesys/A/B', seen: 0 };
for (const raw of [null, undefined, '', '{', '{}', '"x"', '[null,1,[],{}]']) assert.deepEqual(L.readFollows(raw), []);
assert.deepEqual(L.readFollows(JSON.stringify([a, { ...a, seen: 9 }, { ...b, extra: 1 }, { ...a, key: 'Speed/X' }, { ...a, key: 'TCG/' },
  { ...a, key: 'TCG/' + 'x'.repeat(130) }, { key: 'OCG/X', seen: '5' }, { key: 'OCG/X', seen: -1 }])), [a, b]);
assert.deepEqual(L.toggleFollow([b], a.key, 5), [a, b], 'newest first');
assert.deepEqual(L.toggleFollow([a, b], a.key, 9), [b]);
const many = Array.from({ length: 40 }, (_, i) => ({ key: 'TCG/' + i, seen: 0 }));
assert.equal(L.readFollows(JSON.stringify(many)).length, 24);
assert.equal(L.toggleFollow(many.slice(0, 24), a.key, 5).length, 24);
assert.equal(L.newestId([{ id: 3 }, { id: 8 }, { id: 5 }]), 8);
assert.equal(L.newestId([]), 0);
console.log('Follow fixtures passed.');
