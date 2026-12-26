// "New in decks": cards first recorded in a format since the given day, and how many decks play each.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const part = ids => new Map(ids.map(id => [id, 1]));
const deck = (date, main, side = [], format = 'TCG') => ({ main: part(main), extra: new Map(), side: part(side), event: { date, format } });
const found = (decks, format = 'TCG', section) => { const m = L.newCards(decks, d => d.event, '2026-11-20', format, section); return m && Object.fromEntries(m); };
const decks = [deck('2026-11-19', [1], [2]), deck('2026-11-20', [1, 3]), deck('2026-12-01', [3], [3, 4]), deck('2026-12-02', [2, 5], [], 'OCG')];
assert.deepEqual(found(decks), { 3: 2, 4: 1 }); // the first day counts, and Main plus Side is one deck
assert.deepEqual(found(decks, 'TCG', 'side'), { 3: 1, 4: 1 });
assert.deepEqual(found([...decks, deck('2026-12-03', [2])], 'TCG', 'main'), { 3: 2 }); // once in a Side Deck isn't new to decks
const extra = (date, ids, main = []) => ({ ...deck(date, main), extra: part(ids) });
assert.deepEqual(found([extra('2026-11-19', [1], [2]), extra('2026-11-20', [1, 2, 3]), extra('2026-12-01', [3]), deck('2026-12-01', [4])], 'TCG', 'extra'), { 3: 2 });
assert.equal(found(decks, 'OCG'), null); assert.equal(found([]), null); // nothing older to compare

const { events, decks: rows } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const ids = list => new Map(list.filter((_, i) => i % 2 === 0).map(id => [id, 1]));
const real = rows.map(d => { const [main = [], extra = [], side = []] = d.filter(Array.isArray); return { main: ids(main), extra: ids(extra), side: ids(side), event: { date: events[d[1]][1], format: events[d[1]][2] } }; });
const latest = events.map(e => e[1] || '').sort().at(-1), since = new Date(Date.parse(latest) - 30 * 864e5).toISOString().slice(0, 10);
const fresh = L.newCards(real, d => d.event, since, 'TCG');
for (const [id, n] of fresh) {
  const using = real.filter(d => d.event.format === 'TCG' && [d.main, d.extra, d.side].some(p => p.has(id)));
  assert.ok(using.length === n && using.every(d => d.event.date >= since), String(id));
}
console.log(`new cards: ok (${fresh.size} since ${since})`);
