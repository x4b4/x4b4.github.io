// Listed cards that fell once a list began: both windows, formats, small samples and the recorded decks.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { listDrops } = require('../engine.js');
const part = ids => new Map(ids.map(id => [id, 1])), day = '2026-10-19';
const rows = (n, date, main, format = 'TCG', side = []) => Array.from({ length: n }, () => ({ main: part(main), extra: new Map(), side: part(side), event: { date, format } }));
const run = (decks, listed = [1, 2, 3, 4], at = day) => listDrops(decks, d => d.event, at, 'TCG', new Set(listed));

const decks = [
  ...rows(10, '2026-08-20', [1, 2, 9], 'TCG', [2]), ...rows(10, '2026-10-18', [1, 3, 9]), // both ends of the days before
  ...rows(10, '2026-10-19', [3]), ...rows(10, '2026-12-17', [4, 2]),                       // both ends of the days after
  ...rows(90, '2026-08-19', [4]), ...rows(90, '2026-12-18', [1]), ...rows(90, '2026-10-19', [1], 'OCG') // left out
];
// 1 disappeared; 2 and 3 held steady, 4 rose and 9 isn't on the list.
assert.deepEqual(run(decks), [{ id: 1, before: 1, after: 0 }]);
assert.deepEqual(run([...rows(100, '2026-10-01', []), ...rows(4, '2026-10-01', [1]), ...rows(20, day, [])]), []); // under 5 points
assert.deepEqual(run([...rows(5, '2026-10-01', [1, 2]), ...rows(5, '2026-10-01', [2]), ...rows(10, day, [])]).map(c => c.id), [2, 1]);
assert.equal(run([...rows(9, '2026-10-18', [1]), ...rows(50, day, [2])]), null);
assert.equal(run([...rows(50, '2026-10-18', [1]), ...rows(9, day, [2])]), null);
assert.equal(run([]), null); assert.equal(run(decks, [1], 'unknown'), null);

const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name))), data = read('decks.json'), list = read('format_lists.json').formats.TCG;
const cards = flat => new Map(flat.flatMap((id, i) => i % 2 ? [] : [[id, flat[i + 1]]]));
const real = data.decks.map(d => ({ main: cards(d[8]), extra: cards(d[9]), side: cards(d[10]), event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } }));
const drops = run(real, list.rows.map(([id]) => id), list.effective);
if (drops) for (const c of drops) assert.ok(c.before <= 1 && c.after >= 0 && c.before - c.after >= .05);
console.log(`list drops passed (${drops ? drops.length : 'no'} TCG cards fell)`);
