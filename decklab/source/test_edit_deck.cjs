// The research engine must not offer personal deck mutations. Keep the read-only artwork and order checks.
const assert = require('node:assert/strict'), L = require('../engine.js');
const cards = new Map([[10, { type: 'Effect Monster' }], [20, { type: 'Spell Card' }], [30, { type: 'Fusion Monster' }]]), aliases = { 11: 10 };
const read = text => L.parseDeck(text, cards, aliases);
const ydk = (main, extra = [], side = []) => ['#created by Deck Lab', '#main', ...main, '#extra', ...extra, '!side', ...side].join('\n') + '\n';

for (const helper of ['editDeck', 'moveDeck']) assert.equal(Object.hasOwn(L, helper), false, helper);
const start = ydk([11, 20, 10, 20], [30], [11]), parsed = read(start);
assert.deepEqual([...read(ydk([], [30])).extra], [[30, 1]]);
assert.ok(L.isExtra('XYZ Monster') && !L.isExtra('Effect Monster'));
const copy = JSON.stringify(parsed.rawParts);
assert.equal(L.formatParsedDeck(parsed, cards, aliases).text, start, 'recorded artwork and section order survive');
assert.equal(JSON.stringify(parsed.rawParts), copy, 'read-only export leaves the source input intact');
console.log('Read-only deck export and retired edit helpers passed.');
