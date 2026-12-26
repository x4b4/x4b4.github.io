// Cards played as a set: together or not at all, never the deck's core or one-offs.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const run = (from, n) => Array.from({ length: n }, (_, i) => from + i), core = run(1, 13);
const deck = (extra = [], main = [], fill = 100) => ({ main: new Map([...core.map(id => [id, 3]), ...main, [fill, 1]]), extra: new Map(extra) });
const engine = [[50, 3], [51, 1]], monster = [[60, 1]], all = () => true, name = String;
const sets = (decks, ...rest) => L.cardSets(decks, all, name, ...rest);
// Half the lists add the same three cards. Each list's own filler and the core are left out.
const half = [...run(0, 6).map(i => deck(monster, engine, 200 + i)), ...run(0, 6).map(i => deck([], [], 300 + i))];
assert.deepEqual(sets(half), { lists: 12, sets: [{ cards: [{ id: 50, typical: 3 }, { id: 51, typical: 1 }, { id: 60, typical: 1 }], used: 6 }] });
assert.equal(sets(half.slice(0, 9)), null);
// A pair isn't a set, and neither is a group nearly every list plays.
assert.deepEqual(sets([...run(0, 6).map(() => deck([], engine)), ...run(0, 6).map(() => deck())]).sets, []);
assert.deepEqual(sets([...run(0, 11).map(() => deck(monster, engine)), deck()]).sets, []);
// Cards that only overlap by chance stay apart: 70 is in half of the engine's lists and three others.
const chance = half.map((d, i) => [0, 1, 2, 6, 7, 8].includes(i) ? { ...d, extra: new Map([...d.extra, [70, 1]]) } : d);
assert.deepEqual(sets(chance).sets[0].cards.map(c => c.id), [50, 51, 60]);
// Banned cards, wrong sizes and older lists don't count.
assert.deepEqual(L.cardSets(half, id => id !== 60, name).sets, []);
assert.equal(sets(half.map(d => ({ ...d, main: new Map([[1, 3]]) }))), null);
assert.equal(sets([...run(0, 50).map(() => deck()), ...half]).sets.length, 0);
// The recorded lists: every set is really in the lists it claims.
const read = file => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', file), 'utf8')), { aliases } = read('cards.json'), data = read('decks.json');
const part = x => { const m = new Map(); for (let i = 0; i < x.length; i += 2) { const id = aliases[x[i]] ?? x[i]; m.set(id, (m.get(id) || 0) + x[i + 1]); } return m; };
const types = new Map();
for (const d of data.decks) { const [, date, fmt] = data.events[d[1]], key = fmt + d[3]; if (!types.has(key)) types.set(key, []); types.get(key).push({ id: d[0], date, main: part(d[8]), extra: part(d[9]) }); }
let shown = 0;
for (const ds of types.values()) {
  ds.sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);
  const found = sets(ds); if (!found) continue;
  const full = ds.filter(d => L.size(d.main) >= 40 && L.size(d.main) <= 60).slice(0, 50);
  for (const s of found.sets) { shown++; assert.ok(s.cards.length > 2 && s.used >= 2); assert.equal(full.filter(d => s.cards.every(c => d.main.has(c.id) || d.extra.has(c.id))).length, s.used); }
}
assert.ok(shown > 10);
console.log('card sets: ok,', shown, 'shown');
