// Each format's most played deck types: ranking, unnamed decks, dates, small samples and the recorded decks.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { topByFormat } = require('../engine.js');
const rows = (n, date, archetype, format = 'TCG') => Array.from({ length: n }, () => ({ archetype, event: { date, format } }));
const run = (decks, ...rest) => topByFormat(decks, d => d.event, '2026-03-01', '2026-03-31', ...rest);

const out = run([
  ...rows(6, '2026-03-01', 'B'), ...rows(6, '2026-03-31', 'A'), ...rows(8, '2026-03-05', 'Unknown'),
  ...rows(50, '2026-02-28', 'Before'), ...rows(50, '2026-04-01', 'After'),
  ...rows(12, '2026-03-05', 'C', 'Genesys'), ...rows(9, '2026-03-05', 'D', 'OCG')
]);
assert.deepEqual(out, [
  { format: 'TCG', total: 20, top: [{ archetype: 'A', used: 6, share: .3 }, { archetype: 'B', used: 6, share: .3 }] },
  { format: 'Genesys', total: 12, top: [{ archetype: 'C', used: 12, share: 1 }] } // nine OCG decks are too few
]);
assert.deepEqual(run(rows(20, '2026-03-05', 'Unknown')), []);
assert.equal(run([...rows(9, '2026-03-05', 'A'), ...rows(5, '2026-03-05', 'B')], 1)[0].top.length, 1);
assert.deepEqual(run([]), []);

const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/decks.json')));
const real = data.decks.map(d => ({ archetype: d[3], event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } }));
const all = topByFormat(real, d => d.event, '', '9999');
assert.deepEqual(all.map(f => f.format), ['TCG', 'OCG', 'Genesys']);
assert.equal(all.reduce((n, f) => n + f.total, 0), real.length);
console.log('top by format: ok');
