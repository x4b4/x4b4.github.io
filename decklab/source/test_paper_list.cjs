// The printed deck list: every copy lands in one group, for small lists and every recorded deck.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const cards = new Map([[1, 'Effect Monster', 'Beta'], [2, 'Spell Card', 'Pot'], [3, 'Trap Card', 'Imperm'], [4, 'Link Monster', 'Link'], [5, 'Tuner Monster', 'Alpha']].map(([id, type, name]) => [id, { id, type, name }]));
assert.deepEqual(L.paperList({ main: new Map([[1, 3], [5, 2], [2, 1], [3, 2], [99, 1]]), extra: new Map([[4, 1]]), side: new Map([[3, 1]]) }, cards),
  [['Monsters', 5, [['Alpha', 2], ['Beta', 3]]], ['Spells', 1, [['Pot', 1]]], ['Traps', 2, [['Imperm', 2]]], ['Other', 1, [['Card #99', 1]]], ['Extra Deck', 1, [['Link', 1]]], ['Side Deck', 1, [['Imperm', 1]]]]);
assert.deepEqual(L.paperList({ main: new Map(), extra: new Map(), side: new Map() }, cards), []);
const read = f => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', f)));
const { cards: rows, aliases } = read('cards.json'), all = new Map(rows.map(([id, name, type]) => [id, { id, name, type }]));
for (const deck of read('decks.json').decks) {
  const parts = deck.slice(8).map(a => { const m = new Map(); for (let i = 0; i < a.length; i += 2) { const id = aliases[a[i]] ?? a[i]; m.set(id, (m.get(id) || 0) + a[i + 1]); } return m; });
  const list = L.paperList({ main: parts[0], extra: parts[1], side: parts[2] }, all);
  assert.equal(list.reduce((n, g) => n + g[1], 0), parts.reduce((n, m) => n + L.size(m), 0), `deck ${deck[0]}`);
}
console.log('paper list: ok');
