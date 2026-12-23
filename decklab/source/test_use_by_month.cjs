// Monthly shares: month boundaries, formats, small samples and the recorded decks.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { useByMonth } = require('../engine.js');
const rows = (n, date, hit = false, format = 'TCG') => Array.from({ length: n }, () => ({ hit, event: { date, format } }));
const run = (decks, latest = '2026-02-10', format = 'TCG', months) => useByMonth(decks, d => d.event, latest, format, d => d.hit, months);

const out = run([
  ...rows(5, '2025-12-01', true), ...rows(5, '2025-12-31'), // both ends of a month count
  ...rows(20, '2026-01-15'), ...rows(9, '2026-02-01', true), // nine decks are too few
  ...rows(50, '2026-02-11', true), ...rows(50, '2025-08-31', true), // after the snapshot, before the first month
  ...rows(50, '2026-01-15', true, 'OCG')
]);
assert.deepEqual(out.map(r => r.month), ['2025-09', '2025-10', '2025-11', '2025-12', '2026-01', '2026-02']);
assert.deepEqual(out.map(r => r.share), [null, null, null, .5, 0, null]);
assert.deepEqual(out[3], { month: '2025-12', used: 5, total: 10, share: .5 });
assert.deepEqual(run(rows(10, '2026-01-31', true), '2026-03-31', 'TCG', 3).map(r => r.month), ['2026-01', '2026-02', '2026-03']);
assert.deepEqual(run([], ''), []);

const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const latest = data.events.map(e => e[1]).sort().at(-1), real = data.decks.map(d => ({ hit: true, event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } }));
for (const format of ['TCG', 'OCG', 'Genesys']) {
  const got = run(real, latest, format);
  assert.equal(got.reduce((n, r) => n + r.total, 0), real.filter(d => d.event.format === format && d.event.date.slice(0, 7) >= got[0].month).length);
  assert.ok(got.every(r => r.share === (r.total < 10 ? null : 1)));
}
console.log('use by month: ok');
