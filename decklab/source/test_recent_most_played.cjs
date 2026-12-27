const assert = require('node:assert/strict');
const L = require('../engine.js');
const deck = (date, format, main = [], extra = [], side = []) => ({ main: new Map(main), extra: new Map(extra), side: new Map(side), event: { format, date }});
const ds = [
  deck('2026-12-20', 'TCG', [[1, 1]], [[2, 1]], [[1, 2]]),
  deck('2026-11-21', 'TCG', [[1, 2]], [[2, 1]], [[3, 1]]),
  deck('2026-11-20', 'TCG', [[5, 3]], [[2, 1]]),
  deck('2026-12-19', 'TCG', [[3, 1]], [], [[1, 1]]),
  deck('2027-01-19', 'OCG', [[4, 1]]),
  deck('2026-12-21', 'OCG', [[4, 2]]),
  deck('2026-12-20', 'OCG', [[5, 1]]),
  deck('2026-12-32', 'TCG', [[6, 1]]),
  deck('2026-02-30', 'TCG', [[6, 1]]),
  deck('', 'TCG', [[6, 1]]),
];
const recent = (format, section) => L.recentMostPlayed(ds, d => d.event, format, section);
let r = recent('TCG');
assert.deepEqual([r.start, r.end, r.total], ['2026-11-21', '2026-12-20', 3]);
assert.deepEqual(r.ranked, [[1, 3], [2, 2], [3, 2]]);
assert.deepEqual([...r.seen].sort((a,b)=>a[0]-b[0]), [[1, 3], [2, 2], [3, 2]]);
assert.deepEqual(recent('TCG', 'extra').ranked, [[2, 2]]);
assert.equal(recent('TCG', 'extra').total, 3);
assert.deepEqual(recent('TCG', 'main').ranked, [[1, 2], [3, 1]]);
assert.deepEqual(recent('TCG', 'side').ranked, [[1, 2], [3, 1]]);
r = recent('OCG');
assert.deepEqual([r.start, r.end, r.total, r.ranked], ['2026-12-21', '2027-01-19', 2, [[4, 2]]]);
assert.equal(recent('Genesys'), null);
assert.equal(L.recentMostPlayed([], d => d.event, 'TCG'), null);
const all = L.recordedPeriod(ds, d => d.event, 'TCG');
assert.deepEqual([all.start, all.end, all.decks.length], ['2026-11-20', '2026-12-20', 4]);
const longer = L.recordedPeriod(ds, d => d.event, 'TCG', 90);
assert.deepEqual([longer.start, longer.end, longer.decks], ['2026-09-22', '2026-12-20', all.decks]);
assert.deepEqual(L.recordedPeriod(ds, d => d.event, 'TCG', 30).decks, [ds[0], ds[1], ds[3]]);
assert.deepEqual(L.recordedPeriod(ds, d => d.event, 'OCG', 30).decks, [ds[4], ds[5]]);
assert.equal(L.recordedPeriod(ds, d => d.event, 'Genesys'), null);
const allFormats = L.recordedPeriod(ds, d => d.event, 'All', 30);
assert.deepEqual([allFormats.start, allFormats.end, allFormats.decks], ['2026-12-21', '2027-01-19', [ds[4], ds[5]]]);
console.log('Recent card popularity: exact 30 calendar days per format, copies and sections, missing/invalid dates, cross-year boundary');
