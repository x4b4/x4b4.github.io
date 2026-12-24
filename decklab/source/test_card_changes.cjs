// "What's changing" on a deck type page: newest lists against the same number before them.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const deck = (main, extra = [], side = []) => ({ main: new Map(main.map(id => [id, 3])), extra: new Map(extra.map(id => [id, 1])), side: new Map(side.map(id => [id, 2])) });
const CORE = 1, NEW = 2, OLD = 3, FLAT = 4, SIDED = 5;
const recent = Array.from({ length: 10 }, (_, i) => deck([CORE, ...(i < 8 ? [NEW] : []), ...(i < 5 ? [FLAT] : [])], [], i < 2 ? [SIDED] : []));
const before = Array.from({ length: 10 }, (_, i) => deck([CORE, OLD, ...(i < 4 ? [FLAT] : [])]));
const got = L.cardChanges([...recent, ...before], String);
assert.deepEqual(got, { lists: 10, more: [{ id: NEW, before: 0, after: .8 }, { id: SIDED, before: 0, after: .2 }], less: [{ id: OLD, before: 1, after: 0 }] });
// Moving a card between the Main and Side Deck is not a change, and copies don't matter.
const moved = [...Array.from({ length: 10 }, () => deck([CORE], [], [NEW])), ...Array.from({ length: 10 }, () => deck([CORE, NEW], [], [NEW]))];
assert.deepEqual(L.cardChanges(moved, String), { lists: 10, more: [], less: [] });
// Too few lists says nothing; many lists compare only the newest 40.
assert.equal(L.cardChanges([...recent, ...before.slice(1)], String), null);
const many = [...Array.from({ length: 20 }, () => deck([CORE])), ...Array.from({ length: 20 }, () => deck([CORE])), ...Array.from({ length: 30 }, () => deck([OLD]))];
assert.deepEqual(L.cardChanges(many, String), { lists: 20, more: [], less: [] });
const wide = [...Array.from({ length: 10 }, () => deck([1, 2, 3, 4, 5, 6, 7])), ...Array.from({ length: 10 }, () => deck([9]))];
assert.deepEqual(L.cardChanges(wide, String).more.map(r => r.id), [1, 2, 3, 4, 5]);
console.log('card changes: ok');
