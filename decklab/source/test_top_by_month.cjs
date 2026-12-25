// The most played deck types by month: ranking, unnamed decks, small samples and the recorded decks.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { topByMonth } = require('../engine.js');
const rows = (n, date, archetype, format = 'TCG') => Array.from({ length: n }, () => ({ archetype, event: { date, format } }));
const run = (decks, latest = '2026-03-20', ...rest) => topByMonth(decks, d => d.event, latest, 'TCG', ...rest);

const decks = [
  ...rows(6, '2026-01-10', 'Old'), ...rows(4, '2026-01-10', 'Unknown'),
  ...rows(5, '2026-02-10', 'Old'), ...rows(5, '2026-02-28', 'New'),
  ...rows(9, '2026-03-01', 'New'), ...rows(1, '2026-03-01', 'Rare'),
  ...rows(90, '2026-03-21', 'Later'), ...rows(90, '2025-09-30', 'Earlier'), ...rows(90, '2026-03-01', 'Other format', 'OCG')
];
const out = run(decks);
assert.deepEqual(out.map(r => [r.archetype, r.used]), [['New', 14], ['Old', 11]]); // no unnamed, one-off, outside or other-format decks
assert.deepEqual(out[0].months.map(m => m.share), [null, null, null, 0, .5, .9]);
assert.deepEqual(out[1].months.map(m => m.share), [null, null, null, .6, .5, 0]);
assert.equal(run(decks, undefined, 1).length, 1);
assert.deepEqual(run(rows(50, '2026-03-01', 'New')), []); // one month is not a trend
assert.deepEqual(run([], ''), []);

const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const latest = data.events.map(e => e[1]).sort().at(-1), real = data.decks.map(d => ({ archetype: d[3], event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } }));
for (const format of ['TCG', 'OCG', 'Genesys']) for (const r of topByMonth(real, d => d.event, latest, format)) {
  assert.notEqual(r.archetype, 'Unknown');
  assert.equal(r.used, r.months.reduce((n, m) => n + m.used, 0));
}
console.log('top by month: ok');
