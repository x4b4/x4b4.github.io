// Deck types that fell or rose once a list began: both windows, small moves, small samples, unnamed decks and the recorded data.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const { listMoves } = require('../engine.js');
const day = '2026-10-19';
const rows = (n, date, archetype, format = 'TCG') => Array.from({ length: n }, () => ({ archetype, event: { date, format } }));
const run = (decks, at = day, ...rest) => listMoves(decks, d => d.event, at, 'TCG', ...rest);

const decks = [
  ...rows(50, '2026-08-20', 'Gone'), ...rows(30, '2026-10-18', 'Steady'), ...rows(20, '2026-10-18', 'Unknown'),
  ...rows(60, day, 'Fresh'), ...rows(31, '2026-12-17', 'Steady'), ...rows(9, day, ''),
  ...rows(90, '2026-08-19', 'Early'), ...rows(90, '2026-12-18', 'Late'), ...rows(90, day, 'Other', 'OCG') // left out
];
assert.deepEqual(run(decks), { less: [{ archetype: 'Gone', before: .5, after: 0 }], more: [{ archetype: 'Fresh', before: 0, after: .6 }] });
// Biggest first, ties by name, and no more than asked for.
const many = [...rows(20, '2026-10-01', 'B'), ...rows(20, '2026-10-01', 'A'), ...rows(60, '2026-10-01', 'C'), ...rows(10, day, 'D')];
assert.deepEqual(run(many).less.map(r => r.archetype), ['C', 'A', 'B']);
assert.deepEqual(run(many, day, 1).less.map(r => r.archetype), ['C']);
// Two decks can be a big share of a small format.
assert.deepEqual(run([...rows(2, '2026-10-01', 'Two'), ...rows(8, '2026-10-01', 'X'), ...rows(10, day, 'X')]).less, []);
assert.equal(run([...rows(9, '2026-10-18', 'A'), ...rows(50, day, 'B')]), null);
assert.equal(run(decks, 'unknown'), null);

const read = name => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', name))), data = read('decks.json'), { effective } = read('format_lists.json').formats.TCG;
const moved = run(data.decks.map(d => ({ archetype: d[3], event: { date: data.events[d[1]][1], format: data.events[d[1]][2] } })), effective);
if (moved) {
  assert.ok(moved.less.every(r => r.before - r.after >= .02) && moved.more.every(r => r.after - r.before >= .02));
  assert.ok([...moved.less, ...moved.more].every(r => r.archetype !== 'Unknown'));
}
console.log(`list moves passed (${moved ? moved.less.length + moved.more.length : 'no'} TCG deck types moved)`);
