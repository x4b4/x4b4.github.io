// Cards gaining and losing play: 30-day windows, formats, small samples and the recorded decks.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { cardTrends } = require('../engine.js');
const part = ids => new Map(ids.map(id => [id, 1])), latest = '2026-12-20';
const rows = (n, date, main, format = 'TCG', side = []) => Array.from({ length: n }, () => ({ main: part(main), extra: new Map(), side: part(side), event: { date, format } }));
const run = (decks, format = 'TCG', at = latest) => cardTrends(decks, d => d.event, at, format);

const out = run([
  ...rows(5, '2026-10-22', [1, 2]), ...rows(5, '2026-11-20', [1, 3]), // both ends of the earlier window
  ...rows(10, '2026-11-21', [1, 4], 'TCG', [4]), ...rows(10, '2026-12-20', [1, 3]), // both ends of the recent one
  ...rows(30, '2026-10-21', [5]), ...rows(30, '2026-12-21', [5]), ...rows(30, '2026-12-20', [5], 'OCG')
]);
assert.deepEqual(out.get(4), { before: 0, after: .5, change: .5 }); // in Main and Side, still one deck
assert.deepEqual(out.get(2), { before: .5, after: 0, change: -.5 });
assert.ok(!out.has(1) && !out.has(3) && !out.has(5)); // steady cards and other dates or formats
assert.ok(!run([...rows(10, '2026-11-20', [1]), ...rows(8, '2026-12-20', [1]), ...rows(2, '2026-12-20', [1, 9])]).has(9)); // two decks are too few
assert.equal(run([...rows(9, '2026-11-20', [1]), ...rows(50, '2026-12-20', [1])]), null);
assert.equal(run([]), null); assert.equal(run(rows(50, latest, [1]), 'TCG', ''), null);

const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const end = data.events.map(e => e[1]).sort().at(-1), keep = d => new Set(d.flatMap(x => Array.isArray(x) ? x.filter((_, i) => i % 2 === 0) : []));
const real = data.decks.map(d => ({ main: new Map([...keep(d)].map(id => [id, 1])), extra: new Map(), side: new Map(), event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } }));
const trends = run(real, 'TCG', end); assert.ok(trends.size > 20);
for (const t of trends.values()) assert.ok(t.before >= 0 && t.after <= 1 && Math.abs(t.change) >= .01);
console.log(`card trends passed (${trends.size} TCG cards moved)`);
