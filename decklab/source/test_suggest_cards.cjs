// Suggestions follow the theme, not the staples, and never guess from thin evidence.
const assert = require('node:assert/strict');
const L = require('../engine.js');
let next = 0;
const deck = (main, extra = [], side = []) => ({ id: ++next, main: new Map(main.map(id => [id, 3])), extra: new Map(extra.map(id => [id, 1])), side: new Map(side.map(id => [id, 1])) });
const seenIn = decks => { const seen = new Map(); for (const d of decks) for (const id of new Set([...d.main.keys(), ...d.extra.keys(), ...d.side.keys()])) seen.set(id, (seen.get(id) || 0) + 1); return seen; };
const [STAPLE, A, B, C, D, BOSS, TECH, X, Y] = [9, 1, 2, 3, 4, 5, 6, 7, 8];
const theme = Array.from({ length: 10 }, (_, i) => deck([STAPLE, A, B, C, D], i < 6 ? [BOSS] : [], i < 9 ? [TECH] : []));
const decks = [...theme, ...Array.from({ length: 60 }, () => deck([STAPLE, X, Y]))], seen = seenIn(decks);
const suggest = (d, ...rest) => L.suggestCards(d, decks, seen, ...rest);

assert.deepEqual(suggest(deck([STAPLE, A, B])).map(c => [c.id, c.share]), [[C, 1], [D, 1], [BOSS, .6]], 'the theme, not the bigger crowd or side cards');
assert.deepEqual(suggest(deck([STAPLE, A, B]), id => id !== C).map(c => c.id), [D, BOSS], 'forbidden cards are left out');
assert.equal(suggest(deck([STAPLE, A, B]), () => true, 1).length, 1);
assert.deepEqual(suggest(deck([A, B])), [], 'two cards say too little');
assert.deepEqual(suggest(deck([100, 101, 102])), [], 'cards nobody plays');
assert.deepEqual(L.suggestCards(deck([A, B, C]), theme.slice(0, 4), seenIn(theme)), [], 'four decks are too few');
assert.deepEqual(suggest(deck([A, B, C, D], [BOSS])).map(c => c.id), [STAPLE], 'never a card already in the deck');
console.log('Suggested card fixtures passed.');
