// "New" on a deck type: first recorded in its own format since the given day.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const L = require('../engine.js');
const deck = (archetype, date, format = 'TCG') => ({ archetype, event: { date, format } }), ev = d => d.event;
const found = decks => [...L.newTypes(decks, ev, '2026-11-20')];
assert.deepEqual(found([deck('Old', '2026-01-01'), deck('Old', '2026-12-01'), deck('Fresh', '2026-11-20'), deck('Fresh', '2026-12-05')]), ['TCG/Fresh']);
// The same words in another order, or older lists added later in the data, are not a new deck.
assert.deepEqual(found([deck('Branded Toon', '2026-12-01'), deck('Toon Branded', '2026-06-01')]), []);
// Formats are separate, and one with no older records says nothing.
assert.deepEqual(found([deck('Moved', '2026-01-01'), deck('Moved', '2026-12-01', 'OCG'), deck('Base', '2026-01-01', 'OCG'), deck('Alone', '2026-12-01', 'Genesys')]), ['OCG/Moved']);

const { events, decks } = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json'))), all = decks.map(d => ({ archetype: d[3], event: { date: events[d[1]][1], format: events[d[1]][2] } }));
const latest = events.map(e => e[1]).sort().at(-1), since = new Date(Date.parse(latest) - 30 * 864e5).toISOString().slice(0, 10), fresh = L.newTypes(all, ev, since);
for (const key of fresh) assert(all.every(d => `${d.event.format}/${d.archetype}` !== key || d.event.date >= since), key);
console.log(`new types: ok (${fresh.size} since ${since})`);
