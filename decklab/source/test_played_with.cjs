// Often played with: real partners rank above staples, and thin evidence shows nothing.
const assert = require('node:assert/strict');
const L = require('../engine.js');
const deck = (main, extra = [], side = []) => ({ main: new Map(main.map(id => [id, 3])), extra: new Map(extra.map(id => [id, 1])), side: new Map(side.map(id => [id, 1])) });
const STAPLE = 9, CARD = 1, PARTNER = 2, EXTRA = 3, RARE = 4;
const decks = [
  ...Array.from({ length: 8 }, (_, i) => deck([CARD, PARTNER, STAPLE], i < 4 ? [EXTRA] : [], i ? [] : [RARE])),
  ...Array.from({ length: 12 }, () => deck([STAPLE, 7])),
];
const { using, cards } = L.playedWith(CARD, decks);
assert.equal(using, 8);
assert.deepEqual(cards.map(c => [c.id, c.decks, c.share]), [[PARTNER, 8, 1], [EXTRA, 4, .5]]); // no staple, no one-off, not itself
assert.deepEqual(L.playedWith(STAPLE, decks).cards, []);  // in every deck, so nothing stands out
assert.deepEqual(L.playedWith(CARD, decks.slice(4, 8)).cards, []); // four decks are too few
assert.deepEqual(L.playedWith(CARD, []), { using: 0, cards: [] });
assert.equal(L.playedWith(CARD, decks, 1).cards.length, 1);
// A card in both the Main and Side Deck of one list counts once.
const both = Array.from({ length: 5 }, () => deck([CARD, PARTNER], [], [PARTNER]));
assert.deepEqual(L.playedWith(CARD, [...both, ...Array.from({ length: 5 }, () => deck([7]))]).cards.map(c => c.share), [1]);
// Section counts overlap, but All counts each list just once. Related-card
// ranking uses the selected section against every deck in the format.
const split = [
  ...Array.from({ length: 5 }, () => deck([CARD, PARTNER], [], [CARD])),
  ...Array.from({ length: 5 }, () => deck([STAPLE], [], [CARD, RARE])),
  ...Array.from({ length: 10 }, () => deck([STAPLE])),
  deck([STAPLE], [CARD])
];
assert.deepEqual(L.cardSectionUsage(CARD, split), { all: 11, main: 5, extra: 1, side: 10 });
assert.deepEqual(L.cardSectionUsage(99, split), { all: 0, main: 0, extra: 0, side: 0 });
assert.equal(L.playedWith(CARD, split).using, 11);
assert.equal(L.playedWith(CARD, split, 8, 'main').using, 5);
assert.deepEqual(L.playedWith(CARD, split, 8, 'main').cards.map(c => [c.id, c.share]), [[PARTNER, 1]]);
assert.equal(L.playedWith(CARD, split, 8, 'side').using, 10);
assert.deepEqual(L.playedWith(CARD, split, 8, 'side').cards.map(c => [c.id, c.share]), [[PARTNER, .5], [RARE, .5]]);
assert.deepEqual(L.playedWith(CARD, split, 8, 'extra'), { using: 1, cards: [] });
console.log('played with: ok');
