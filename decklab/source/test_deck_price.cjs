// What a recorded deck costs: exact totals, and no price at all when something is missing.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const cards = new Map([[1, 0.5], [2, 10], [3, null], [4, 2.25]].map(([id, price]) => [id, { id, price }]));
const deck = (main, extra = [], side = []) => ({ main: new Map(main), extra: new Map(extra), side: new Map(side) });
assert.equal(L.deckPrice(deck([[1, 40]]), cards), 20);
assert.equal(L.deckPrice(deck([[1, 40]], [[2, 1]], [[4, 2]]), cards), 34.5); // Extra and Side count
assert.equal(L.deckPrice(deck([[1, 39]]), cards), null); // an incomplete list isn't a cheap one
assert.equal(L.deckPrice(deck([[1, 40]], [[3, 1]]), cards), null); // no price
assert.equal(L.deckPrice(deck([[1, 40]], [], [[99, 1]]), cards), null); // unknown card
// All copies count, in every section, and unpriced cards are left out.
const list = deck([[1, 37], [2, 2], [3, 1]], [[4, 1]], [[2, 1], [4, 2]]);
assert.deepEqual(L.priciestCards(list, cards, 2), [{ id: 2, copies: 3, cost: 30, share: 30 / 55.25 }, { id: 1, copies: 37, cost: 18.5, share: 18.5 / 55.25 }]);
assert.deepEqual(L.priciestCards(list, cards).map(r => r.id), [2, 1, 4]);
assert.deepEqual(L.priciestCards(deck([[3, 3]]), cards), []);
// A typical list: the priciest cards, then the others as one sum. Unpriced cards are counted, not guessed.
const typical = L.typicalCost({ main: new Map([[1, 37], [2, 2], [3, 1]]), extra: new Map([[4, 1]]) }, cards, 1);
assert.deepEqual(typical, { total: 40.75, top: [{ id: 2, copies: 2, cost: 20, share: 20 / 40.75 }], unpriced: 1, rest: { copies: 38, cost: 20.75 } });
assert.equal(L.typicalCost({}, cards).total, 0);
assert.equal(L.typicalCost({ main: undefined, extra: undefined }, cards).total, 0);
const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name), 'utf8')), c = read('cards.json');
const known = new Map(c.cards.map(r => [r[0], { price: r[8] || null }]));
const part = a => { const m = new Map(); for (let i = 0; i < a.length; i += 2) { const id = c.aliases[a[i]] ?? a[i]; m.set(id, (m.get(id) || 0) + a[i + 1]); } return m; };
const prices = read('decks.json').decks.map(d => L.deckPrice(deck(part(d[8]), part(d[9]), part(d[10])), known)).filter(p => p != null);
assert.ok(prices.length > 1000 && prices.every(p => p > 0));
console.log(`deck price: ok (${prices.length} recorded lists priced)`);
