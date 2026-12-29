// Personal-draft links are retired. Recorded YDK downloads still round-trip exact artwork and copies.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const { cards: rows, aliases } = read('cards.json'), cards = new Map(rows.map(([id, name, type]) => [id, { name, type }]));

for (const helper of ['shareCode', 'readShare']) assert.equal(Object.hasOwn(L, helper), false, helper);
let checked = 0;
for (const row of read('decks.json').decks) {
  const parts = row.slice(-3), ydk = L.formatYdk(parts, cards, aliases).text; if (!ydk) continue;
  const parsed = L.parseDeck(ydk, cards, aliases);
  assert.deepEqual(parsed.unknown, []);
  assert.equal(L.formatParsedDeck(parsed, cards, aliases).text, ydk);
  checked++;
}
assert.ok(checked > 4000);
const partial = L.parseDeck('ydke://AAAAA!!!', cards, aliases);
assert.ok(partial.unknown.length && !L.formatParsedDeck(partial, cards, aliases).text, 'an incomplete link cannot pass as a whole list');
console.log(`Retired share helpers absent; ${checked} recorded downloads still round-trip.`);
