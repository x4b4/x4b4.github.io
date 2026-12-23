// A shared link gives back exactly the same deck, artwork and copies included, and bad links are refused.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8'));
const { cards: rows, aliases } = read('cards.json'), cards = new Map(rows.map(([id, name, type]) => [id, { name, type }]));

let checked = 0, longest = 0;
for (const row of read('decks.json').decks) {
  const parts = row.slice(-3), ydk = L.formatYdk(parts, cards, aliases).text; if (!ydk) continue;
  const code = L.shareCode(parts), shared = L.readShare('OCG/' + code);
  assert.match(code, /^[\w.-]+$/, 'nothing in the link needs escaping');
  assert.equal(shared.fmt, 'OCG');
  assert.equal(L.formatParsedDeck(L.parseDeck(shared.q, cards, aliases), cards, aliases).text, ydk);
  checked++; longest = Math.max(longest, code.length);
}
assert.ok(checked > 4000); assert.ok(longest < 700, `${longest} characters`);
assert.equal(L.shareCode([[0xfffffffb, 1], [], []]), '-____w..', 'large codes survive');

for (const bad of ['', 'TCG', 'TCG/', 'TCG/..', 'TCG/abc', 'TCG/a.b', 'TCG/a.b.c.d', 'Speed/AAAA..', 'TCG/<b>..', 'TCG/a b..', null]) assert.equal(L.readShare(bad), null, String(bad));
const cut = L.parseDeck(L.readShare('TCG/AAAAA..').q, cards, aliases);
assert.ok(cut.unknown.length && !L.formatParsedDeck(cut, cards, aliases).text, 'a cut-off link never passes as a whole deck');
console.log(`Shared link fixtures and ${checked} recorded decks passed; longest ${longest} characters.`);
