// Adding and removing single copies keeps artwork, order and the other sections.
const assert = require('node:assert/strict'), L = require('../engine.js');
const cards = new Map([[10, { type: 'Effect Monster' }], [20, { type: 'Spell Card' }], [30, { type: 'Fusion Monster' }]]), aliases = { 11: 10 };
const read = text => L.parseDeck(text, cards, aliases);
const edit = (text, ...change) => L.editDeck(read(text).rawParts, aliases, ...change);
const ydk = (main, extra = [], side = []) => ['#created by Deck Lab', '#main', ...main, '#extra', ...extra, '!side', ...side].join('\n') + '\n';

const start = ydk([11, 20, 10, 20], [30], [11]);
assert.equal(edit(start, 'main', 10, 1), ydk([11, 20, 10, 10, 20], [30], [11]), 'next to the last copy');
assert.equal(edit(start, 'main', 10, -1), ydk([11, 20, 20], [30], [11]), 'the last copy goes, the rest stay');
assert.equal(edit(start, 'side', 10, 1), ydk([11, 20, 10, 20], [30], [11, 11]), 'same artwork as the copy already there');
assert.equal(edit(ydk([11]), 'side', 10, 1), ydk([11], [], [11]), 'same artwork as another section');
assert.equal(edit(start, 'side', 20, 1), ydk([11, 20, 10, 20], [30], [11, 20]));
assert.equal(edit(start, 'side', 20, -1), start, 'nothing to remove');
assert.equal(edit('', 'extra', 30, 1), ydk([], [30]), 'the first card of a new deck');
assert.deepEqual([...read(ydk([], [30])).extra], [[30, 1]]);
assert.equal(edit(ydk([], [30]), 'extra', 30, -1), '', 'an empty deck is empty text');
assert.equal(edit(edit(start, 'main', 20, 1), 'main', 20, -1), start, 'minus undoes plus');
assert.ok(L.isExtra('XYZ Monster') && !L.isExtra('Effect Monster'));
console.log('Deck editing fixtures passed.');
